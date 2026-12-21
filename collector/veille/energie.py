"""Énergie : graphes calculés à partir des données éCO2mix de RTE (ODRÉ)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

import httpx

API = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{jeu}/records"
EXPORT = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{jeu}/exports/json"
FICHE = "https://odre.opendatasoft.com/explore/dataset/{jeu}/"
CONSOLIDE, TEMPS_REEL = "eco2mix-national-cons-def", "eco2mix-national-tr"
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


def un_mois_avant(t: datetime) -> datetime:
    """Même jour et même heure de Paris le mois précédent (dernier jour du mois s'il est plus court)."""
    local = t.astimezone(PARIS)
    fin_precedent = local.date().replace(day=1) - timedelta(days=1)
    jour = fin_precedent.replace(day=min(local.day, fin_precedent.day))
    return datetime.combine(jour, local.time(), tzinfo=PARIS).astimezone(timezone.utc)


def collecter_mois(http: httpx.Client, maintenant: datetime | None = None) -> dict:
    maintenant = maintenant or datetime.now(timezone.utc)
    depuis = un_mois_avant(maintenant) - timedelta(days=15)  # marge si les données ont du retard
    reel = lire_puissances(http, TEMPS_REEL, depuis)
    # Les mois consolidés quittent le temps réel et passent au pas de 30 min : chaque valeur est
    # la puissance moyenne de la demi-heure, elle vaut donc pour ses deux quarts d'heure.
    consolide = lire_puissances(http, CONSOLIDE, depuis)
    mesures = {**reel, **{t + k * QUART: v for t, v in consolide.items() for k in (0, 1)}}
    if not mesures:
        raise ValueError("aucune donnée éCO2mix")
    fin = max(mesures)
    debut = un_mois_avant(fin)
    n = int((fin - debut) / QUART) + 1
    valeurs = [mesures.get(debut + k * QUART) for k in range(n)]
    note = ("Exports nets moins production des centrales au gaz et au fioul. Au-dessus de zéro, la France exporte "
            "plus que ce que ces centrales produisent. Flux physiques aux frontières, un relevé toutes les 15 minutes")
    note += ", 30 minutes pour les jours déjà consolidés." if any(t >= debut for t in consolide) else "."
    return {
        "type": "puissance",
        "unite": "MW",
        "debut": debut.isoformat(),
        "pas_minutes": 15,
        "valeurs": valeurs,
        "avertissement": note + " Données provisoires.",
        "sources": [{"nom": "RTE, éCO2mix temps réel", "url": FICHE.format(jeu=TEMPS_REEL)}],
    }
