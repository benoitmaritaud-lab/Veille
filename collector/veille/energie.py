"""Énergie : graphes calculés à partir des données éCO2mix de RTE (ODRÉ)."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

import httpx

API = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{jeu}/records"
EXPORT = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{jeu}/exports/json"
FICHE = "https://odre.opendatasoft.com/explore/dataset/{jeu}/"
CONSOLIDE, TEMPS_REEL = "eco2mix-national-cons-def", "eco2mix-national-tr"
NUCLEAIRE_HORAIRE = "production-nette-nucleaire"  # depuis 2001, alors qu'éCO2mix commence en 2012
PARIS = ZoneInfo("Europe/Paris")
ANNEES = 5
TROU_MAX = 5  # jours consécutifs sans donnée que l'on accepte d'interpoler

Jour = tuple[float, float]  # (nucléaire, exports nets), en TWh


def il_y_a(d: date, annees: int) -> date:
    """Même date, n années plus tôt (le 29 février devient le 28)."""
    try:
        return d.replace(year=d.year - annees)
    except ValueError:
        return d.replace(year=d.year - annees, day=28)


def heures(d: date) -> float:
    """Durée réelle du jour à Paris : 23, 24 ou 25 h selon les changements d'heure."""
    debut = datetime(d.year, d.month, d.day, tzinfo=PARIS)
    suivant = d + timedelta(days=1)
    fin = datetime(suivant.year, suivant.month, suivant.day, tzinfo=PARIS)
    return (fin.timestamp() - debut.timestamp()) / 3600


def lire_jours(http: httpx.Client, jeu: str, depuis: date, aujourdhui: date) -> dict[date, Jour]:
    """Énergie par jour complet : puissance moyenne (MW) × durée du jour."""
    r = http.get(API.format(jeu=jeu), params={
        "select": "date, avg(nucleaire) as nucleaire, avg(ech_physiques) as echanges, "
                  "count(nucleaire) as n, count(ech_physiques) as m",
        "where": f"date_heure >= date'{depuis.isoformat()}'",
        "group_by": "date",
        "limit": 20000,
    })
    r.raise_for_status()
    lignes = [x for x in r.json()["results"] if x["nucleaire"] is not None and x["echanges"] is not None]
    if not lignes:
        return {}
    # Un jour en cours de publication a moins de relevés que les autres : on l'écarte.
    seuil = 0.9 * median(min(x["n"], x["m"]) for x in lignes)
    jours = {}
    for x in lignes:
        d = date.fromisoformat(x["date"][:10])
        if d < aujourdhui and min(x["n"], x["m"]) >= seuil:
            twh = heures(d) / 1e6
            # éCO2mix compte les imports en positif : on inverse pour obtenir les exports nets.
            jours[d] = (x["nucleaire"] * twh, -x["echanges"] * twh)
    return jours


def combler(jours: dict[date, Jour]) -> tuple[dict[date, Jour], int]:
    """Interpole les petits trous ; au-delà de TROU_MAX jours, le cumul serait faux : erreur."""
    dates = sorted(jours)
    out, combles = dict(jours), 0
    for a, b in zip(dates, dates[1:]):
        trou = (b - a).days - 1
        if trou > TROU_MAX:
            raise ValueError(f"données absentes du {a} au {b}")
        for k in range(1, trou + 1):
            p = k / (trou + 1)
            out[a + timedelta(days=k)] = tuple(u + (v - u) * p for u, v in zip(jours[a], jours[b]))
            combles += 1
    return out, combles


def cumuls_glissants(jours: dict[date, Jour], annees: int = ANNEES) -> list[dict]:
    """Un point par semaine, calé sur la dernière date : total des 12 mois qui s'achèvent ce jour-là."""
    fin, premier = max(jours), min(jours)
    debut = il_y_a(fin, annees)
    if il_y_a(debut, 1) + timedelta(days=1) < premier:
        raise ValueError(f"historique trop court : commence le {premier}")
    dates, d = {debut, *(il_y_a(fin, n) for n in range(annees))}, fin
    while d > debut:
        dates.add(d)
        d -= timedelta(days=7)

    total, courant = {premier - timedelta(days=1): (0.0, 0.0)}, (0.0, 0.0)
    for d in sorted(jours):
        courant = (courant[0] + jours[d][0], courant[1] + jours[d][1])
        total[d] = courant
    return [{"date": d.isoformat(),
             "valeurs": [round(a - b, 1) for a, b in zip(total[d], total[il_y_a(d, 1)])]} for d in sorted(dates)]


def collecter(http: httpx.Client, today: date | None = None) -> dict:
    today = today or datetime.now(PARIS).date()
    depuis = il_y_a(today, ANNEES + 1) - timedelta(days=60)  # marge si les données ont du retard
    # Les données consolidées remplacent celles du temps réel dès qu'elles existent.
    jours = {**lire_jours(http, TEMPS_REEL, depuis, today), **lire_jours(http, CONSOLIDE, depuis, today)}
    if not jours:
        raise ValueError("aucune donnée éCO2mix")
    jours, combles = combler(jours)
    note = ("Chaque point est le total des 12 mois précédents. Exports nets : flux physiques aux frontières, "
            "exports moins imports. Les derniers mois sont provisoires.")
    if combles:
        note += f" {combles} jour(s) sans donnée estimé(s) par interpolation."
    return {
        "type": "courbes",
        "unite": "TWh",
        "derniere_date": max(jours).isoformat(),
        "series": ["Production nucléaire", "Exports nets d'électricité"],
        "points": cumuls_glissants(jours),
        "avertissement": note,
        "sources": [{"nom": "RTE, éCO2mix consolidé", "url": FICHE.format(jeu=CONSOLIDE)},
                    {"nom": "RTE, éCO2mix temps réel", "url": FICHE.format(jeu=TEMPS_REEL)}],
    }


QUART = timedelta(minutes=15)


def lire_puissances(http: httpx.Client, jeu: str, depuis: datetime) -> dict[datetime, int]:
    """Exports nets - (gaz + fioul), en MW, à chaque relevé complet."""
    r = http.get(EXPORT.format(jeu=jeu), params={
        "select": "date_heure, ech_physiques, gaz, fioul",
        "where": f"date_heure >= date'{depuis:%Y-%m-%dT%H:%M:%SZ}'",
        "order_by": "date_heure",
        "timezone": "UTC",
    })
    r.raise_for_status()
    return {datetime.fromisoformat(x["date_heure"]): round(-x["ech_physiques"] - x["gaz"] - x["fioul"])
            for x in r.json() if None not in (x["ech_physiques"], x["gaz"], x["fioul"])}


def collecter_puissance(http: httpx.Client, maintenant: datetime | None = None) -> dict:
    """Un an d'historique au pas de 15 minutes ; la page choisit la période affichée."""
    maintenant = maintenant or datetime.now(timezone.utc)
    depuis = maintenant - timedelta(days=365 + 15)  # marge si les données ont du retard
    reel = lire_puissances(http, TEMPS_REEL, depuis)
    # Les mois consolidés quittent le temps réel et passent au pas de 30 min : chaque valeur est
    # la puissance moyenne de la demi-heure, elle vaut donc pour ses deux quarts d'heure.
    consolide = lire_puissances(http, CONSOLIDE, depuis)
    mesures = {**reel, **{t + k * QUART: v for t, v in consolide.items() for k in (0, 1)}}
    if not mesures:
        raise ValueError("aucune donnée éCO2mix")
    fin = max(mesures)
    debut = max(min(mesures), fin - timedelta(days=365))
    n = int((fin - debut) / QUART) + 1
    note = ("Exports nets moins production des centrales au gaz et au fioul. Au-dessus de zéro, la France exporte "
            "plus que ce que ces centrales produisent. Flux physiques aux frontières, un relevé toutes les 15 minutes")
    if consolide:
        note += f" (30 minutes jusqu'au {max(consolide).astimezone(PARIS):%d/%m/%Y})"
    return {
        "type": "puissance",
        "unite": "MW",
        "debut": debut.isoformat(),
        "pas_minutes": 15,
        "valeurs": [mesures.get(debut + k * QUART) for k in range(n)],
        "avertissement": note + ". Les derniers mois sont provisoires.",
        "sources": [{"nom": "RTE, éCO2mix temps réel", "url": FICHE.format(jeu=TEMPS_REEL)},
                    {"nom": "RTE, éCO2mix consolidé", "url": FICHE.format(jeu=CONSOLIDE)}],
    }


PREMIERE_ANNEE, DEBUT_ECO2MIX = 2010, date(2012, 1, 1)


def lire_nucleaire_avant_eco2mix(http: httpx.Client) -> dict[date, float]:
    """Puissance nucléaire moyenne de chaque jour (MW), de PREMIERE_ANNEE à fin 2011."""
    r = http.get(EXPORT.format(jeu=NUCLEAIRE_HORAIRE), params={
        "select": "horodate, production_nette",
        "where": f"horodate >= date'{PREMIERE_ANNEE - 1}-12-31' and horodate < date'{DEBUT_ECO2MIX}'",
        "order_by": "horodate",
        "timezone": "UTC",
    })
    r.raise_for_status()
    par_jour: dict[date, list[float]] = {}
    for x in r.json():
        d = datetime.fromisoformat(x["horodate"]).astimezone(PARIS).date()
        if x["production_nette"] is not None and PREMIERE_ANNEE <= d.year < DEBUT_ECO2MIX.year:
            par_jour.setdefault(d, []).append(x["production_nette"] * 1000)  # GWh sur une heure
    return {d: sum(v) / len(v) for d, v in par_jour.items() if len(v) >= 22}


def collecter_nucleaire_annees(http: httpx.Client, today: date | None = None) -> dict:
    """Puissance nucléaire moyenne journalière, une série de janvier à décembre par année."""
    today = today or datetime.now(PARIS).date()
    energie = {**lire_jours(http, TEMPS_REEL, DEBUT_ECO2MIX, today), **lire_jours(http, CONSOLIDE, DEBUT_ECO2MIX, today)}
    jours = {**lire_nucleaire_avant_eco2mix(http), **{d: e[0] * 1e6 / heures(d) for d, e in energie.items()}}
    if not jours or min(jours) != date(PREMIERE_ANNEE, 1, 1):
        raise ValueError(f"historique nucléaire incomplet : commence le {min(jours, default=None)}")
    combler({d: (v, 0.0) for d, v in jours.items()})  # refuse un historique troué
    fin = max(jours)
    annees = {}
    for a in range(PREMIERE_ANNEE, fin.year + 1):
        debut, dernier = date(a, 1, 1), min(fin, date(a, 12, 31))
        valeurs = [jours.get(debut + timedelta(days=k)) for k in range((dernier - debut).days + 1)]
        annees[str(a)] = [None if v is None else round(v) for v in valeurs]
    return {
        "type": "annees",
        "unite": "MW",
        "derniere_date": fin.isoformat(),
        "annees": annees,
        "avertissement": "Puissance moyenne de chaque jour. Les derniers mois sont provisoires.",
        "sources": [{"nom": "RTE, éCO2mix (depuis 2012)", "url": FICHE.format(jeu=CONSOLIDE)},
                    {"nom": "RTE, production nette nucléaire (2010 et 2011)", "url": FICHE.format(jeu=NUCLEAIRE_HORAIRE)}],
    }


ESSAIS, PAUSE_S = 6, 60


def fin_des_donnees(sujet: dict) -> datetime:
    """Instant jusqu'auquel vont les données d'un graphe."""
    if "derniere_date" in sujet:
        d = date.fromisoformat(sujet["derniere_date"]) + timedelta(days=1)
        return datetime(d.year, d.month, d.day, tzinfo=PARIS)
    pas = timedelta(minutes=sujet["pas_minutes"])
    return datetime.fromisoformat(sujet["debut"]) + pas * len(sujet["valeurs"])


def a_jour(sujet: dict, maintenant: datetime) -> bool:
    """Les données journalières doivent aller jusqu'à hier soir, les relevés à pas fin jusqu'à il y a moins de 3 h."""
    if "derniere_date" in sujet:
        j = maintenant.astimezone(PARIS).date()
        return fin_des_donnees(sujet) >= datetime(j.year, j.month, j.day, tzinfo=PARIS)
    return maintenant - fin_des_donnees(sujet) < timedelta(hours=3)


def collecter_fiable(collecte, http: httpx.Client, precedent: dict | None = None, pause=time.sleep) -> dict:
    """RTE recharge chaque matin sa table temps réel : lue à ce moment-là, elle est tronquée.

    On réessaie donc tant que les données sont en retard, sans jamais remplacer
    le graphe déjà publié par un graphe plus ancien.
    """
    meilleur, erreur = None, None
    for essai in range(ESSAIS):
        if essai:
            pause(PAUSE_S)
        try:
            r = collecte(http)
        except (httpx.HTTPError, ValueError) as e:
            erreur = e
            continue
        if meilleur is None or fin_des_donnees(r) > fin_des_donnees(meilleur):
            meilleur = r
        if a_jour(r, datetime.now(timezone.utc)):
            return r
    if precedent and precedent.get("type") in ("courbes", "puissance", "annees") and precedent.get("statut") != "erreur" \
            and (meilleur is None or fin_des_donnees(precedent) > fin_des_donnees(meilleur)):
        meilleur = {k: v for k, v in precedent.items() if k not in ("id", "titre", "mis_a_jour", "statut", "erreurs")}
    if meilleur is None:
        raise erreur
    return {**meilleur, "erreurs": ["données RTE en retard au moment de la collecte"]}
