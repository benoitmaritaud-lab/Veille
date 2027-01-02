"""Prix au m² à partir des DVF géolocalisées (Etalab, data.gouv.fr).

Le collecteur demande chaque jour à l'API de data.gouv.fr la liste des fichiers du jeu de
données (un par année, France entière). Il ne les télécharge que si une nouvelle livraison
est parue, en général en avril et en octobre ; sinon il garde les ventes déjà publiées.
"""
from __future__ import annotations

import csv
import gzip
import io
import math
import os
import re
import statistics
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict

import httpx

DATASET_URL = "https://www.data.gouv.fr/api/1/datasets/demandes-de-valeurs-foncieres-geolocalisees/"
FICHIER_ANNEE = re.compile(r"/full-(\d{4})(-s[12])?\.csv\.gz$")
METHODE = 1  # à augmenter quand le calcul change, pour tout recalculer sans attendre une livraison
GEOCODE_URL = "https://data.geopf.fr/geocodage/search"
TYPES_LOGEMENT = {"Appartement", "Maison"}
TYPES_SUIVIS = {"Appartement"}  # seuls les appartements sont suivis
PRIX_M2_MIN, PRIX_M2_MAX = 500, 25000


@dataclass
class Vente:
    id: str
    date: str
    type: str
    surface: float
    pieces: int | None
    prix: float
    prix_m2: float
    adresse: str
    lat: float | None
    lon: float | None
    distance_m: float | None = None


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _float(v: str) -> float | None:
    try:
        return float(v) if v not in ("", None) else None
    except ValueError:
        return None


def parse_ventes(csv_text: str, commune: str | None = None) -> list[Vente]:
    """Regroupe les lignes par mutation et garde les ventes d'un seul logement.

    Une mutation DVF peut compter plusieurs lignes (plusieurs lots, parcelles ou
    cultures). On ne garde que les ventes portant sur un unique logement, pour
    que le prix au m² ait un sens.
    """
    mutations: dict[str, list[dict]] = {}
    for row in csv.DictReader(io.StringIO(csv_text)):
        if commune and row["code_commune"] != commune:
            continue
        mutations.setdefault(row["id_mutation"], []).append(row)

    ventes: list[Vente] = []
    for mid, rows in mutations.items():
        first = rows[0]
        # Seules les ventes classiques : les ventes en l'état futur d'achèvement (VEFA,
        # neuf sur plan), adjudications et échanges sont exclus.
        if first.get("nature_mutation") != "Vente":
            continue
        locaux = {
            (r["type_local"], r["surface_reelle_bati"], r.get("nombre_pieces_principales", ""), r.get("id_parcelle", ""))
            for r in rows
            if r.get("type_local") in TYPES_LOGEMENT
        }
        autres_bati = any(r.get("type_local") == "Local industriel. commercial ou assimilé" for r in rows)
        if len(locaux) != 1 or autres_bati:
            continue
        type_local, surface_s, pieces_s, _ = next(iter(locaux))
        if type_local not in TYPES_SUIVIS:
            continue
        surface, prix = _float(surface_s), _float(first.get("valeur_fonciere", ""))
        if not surface or surface < 9 or not prix:
            continue
        prix_m2 = prix / surface
        if not PRIX_M2_MIN <= prix_m2 <= PRIX_M2_MAX:
            continue
        loc = next((r for r in rows if r.get("type_local") in TYPES_LOGEMENT), first)
        numero = (loc.get("adresse_numero") or "").strip()
        voie = (loc.get("adresse_nom_voie") or "").strip()
        ventes.append(Vente(
            id=mid,
            date=first["date_mutation"],
            type=type_local,
            surface=surface,
            pieces=int(pieces_s) if pieces_s.isdigit() else None,
            prix=prix,
            prix_m2=round(prix_m2),
            adresse=f"{numero} {voie}".strip(),
            lat=_float(loc.get("latitude", "")),
            lon=_float(loc.get("longitude", "")),
        ))
    return ventes


def _semestre(d: str) -> str:
    y, m = d[:4], int(d[5:7])
    return f"{y}-S{1 if m <= 6 else 2}"


def _mediane(vals: list[float]) -> int | None:
    return round(statistics.median(vals)) if vals else None


def statistiques(ventes: list[Vente]) -> dict:
    par_type = {}
    for t in sorted(TYPES_SUIVIS):
        vs = [v for v in ventes if v.type == t]
        series: dict[str, list[float]] = {}
        for v in vs:
            series.setdefault(_semestre(v.date), []).append(v.prix_m2)
        par_type[t] = {
            "nombre": len(vs),
            "mediane_m2": _mediane([v.prix_m2 for v in vs]),
            "par_semestre": [
                {"periode": p, "mediane_m2": _mediane(series[p]), "nombre": len(series[p])}
                for p in sorted(series)
            ],
        }
    return par_type


def geocode(http: httpx.Client, adresse: str) -> tuple[float, float]:
    r = http.get(GEOCODE_URL, params={"q": adresse, "limit": 1, "index": "address"})
    r.raise_for_status()
    lon, lat = r.json()["features"][0]["geometry"]["coordinates"]
    return lat, lon


def fichiers_annuels(http: httpx.Client) -> list[dict]:
    """Les fichiers annuels de la livraison en cours, du plus ancien au plus récent."""
    r = http.get(DATASET_URL)
    r.raise_for_status()
    fichiers = [
        {"url": x["url"], "modifie_le": x["last_modified"][:19]}
        for x in r.json()["resources"]
        if FICHIER_ANNEE.search(x["url"])
    ]
    if not fichiers:  # mieux vaut une alerte visible que des ventes figées sans explication
        raise ValueError("aucun fichier DVF annuel trouvé sur data.gouv.fr")
    return sorted(fichiers, key=lambda f: FICHIER_ANNEE.search(f["url"]).group(0))


def lire_fichier(http: httpx.Client, url: str, communes: set[str]) -> dict[str, str]:
    """Télécharge un fichier national et n'en garde que les lignes des communes, en CSV."""
    with tempfile.TemporaryFile() as tmp:
        with http.stream("GET", url) as r:
            r.raise_for_status()
            for bloc in r.iter_raw():
                tmp.write(bloc)
        tmp.seek(0)
        with gzip.open(tmp, "rt", encoding="utf-8", newline="") as f:
            entete = next(f)
            lignes = {c: [entete] for c in communes}
            for ligne in f:
                for c in communes:
                    if f",{c}," in ligne:
                        lignes[c].append(ligne)
    return {c: "".join(ls) for c, ls in lignes.items()}


class Livraison:
    """La livraison DVF en cours ; les fichiers ne sont lus qu'une fois pour tous les quartiers."""

    def __init__(self, http: httpx.Client, communes: set[str]):
        self.http, self.communes = http, communes
        self._fichiers: list[dict] | None = None
        self._ventes: dict[str, list[Vente]] | None = None

    @property
    def fichiers(self) -> list[dict]:
        if self._fichiers is None:
            self._fichiers = fichiers_annuels(self.http)
        return self._fichiers

    def ventes(self, commune: str) -> list[Vente]:
        if self._ventes is None:
            with ThreadPoolExecutor(3) as pool:
                extraits = list(pool.map(lambda f: lire_fichier(self.http, f["url"], self.communes), self.fichiers))
            self._ventes = {c: [v for e in extraits for v in parse_ventes(e[c], c)] for c in self.communes}
        return self._ventes[commune]


def collecter(http: httpx.Client, quartier: dict, livraison: Livraison, publie: dict | None = None) -> dict:
    """Les ventes du quartier. `publie` : le sujet déjà en ligne, gardé si rien n'a changé.

    Si la source est en panne, les ventes déjà en ligne restent affichées avec une alerte.
    """
    garde = None
    if publie and publie.get("ventes"):
        garde = {k: v for k, v in publie.items() if k not in ("id", "titre", "statut", "erreur", "erreurs", "mis_a_jour")}
    try:
        return _collecter(http, quartier, livraison, garde)
    except Exception as e:
        if not garde:
            raise
        return {**garde, "erreurs": [f"{e.__class__.__name__}: {e}"[:300]]}


def _collecter(http: httpx.Client, quartier: dict, livraison: Livraison, garde: dict | None) -> dict:
    adresse = os.environ.get(quartier.get("adresse_secret", ""), "").strip()
    if adresse:
        lat, lon = geocode(http, adresse)
    else:
        lat, lon = quartier["centre_defaut"]
    rayon = quartier.get("rayon_m", 600)
    centre = [round(lat, 3), round(lon, 3)]  # arrondi à ~100 m pour ne pas publier l'adresse exacte
    fichiers = livraison.fichiers
    version = {"methode": METHODE, "centre": centre, "rayon_m": rayon, "fichiers": fichiers}
    if garde and garde.get("version") == version:
        return garde

    toutes = livraison.ventes(quartier["code_insee"])
    if not toutes:
        raise ValueError("aucune vente dans la nouvelle livraison DVF")
    proches = []
    for v in toutes:
        if v.lat is None or v.lon is None:
            continue
        v.distance_m = round(haversine_m(lat, lon, v.lat, v.lon))
        if v.distance_m <= rayon:
            proches.append(v)
    proches.sort(key=lambda v: v.date, reverse=True)

    return {
        "type": "dvf",
        "centre": centre,
        "rayon_m": rayon,
        "derniere_vente": proches[0].date if proches else None,
        "livraison": max(f["modifie_le"] for f in fichiers)[:10],
        "version": version,
        "quartier": statistiques(proches),
        "commune": statistiques(toutes),
        "ventes": [asdict(v) for v in proches[:300]],
        "sources": [{"nom": "DVF géolocalisées (Etalab / DGFiP)", "url": "https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees"}],
        "avertissement": "Nouveautés vérifiées chaque jour. Les données paraissent en avril et en octobre, avec environ six mois de décalage. Ventes d'un seul logement uniquement, hors ventes sur plan (VEFA).",
    }
