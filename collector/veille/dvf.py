"""Prix au m² à partir des DVF géolocalisées (Etalab, data.gouv.fr).

Source : https://files.data.gouv.fr/geo-dvf/latest/csv/{annee}/communes/{dep}/{insee}.csv
Les fichiers sont publiés deux fois par an, avec environ six mois de décalage.
"""
from __future__ import annotations

import csv
import io
import math
import os
import statistics
from dataclasses import dataclass, asdict
from datetime import date

import httpx

GEO_DVF_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/{annee}/communes/{dep}/{insee}.csv"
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


def parse_ventes(csv_text: str) -> list[Vente]:
    """Regroupe les lignes par mutation et garde les ventes d'un seul logement.

    Une mutation DVF peut compter plusieurs lignes (plusieurs lots, parcelles ou
    cultures). On ne garde que les ventes portant sur un unique logement, pour
    que le prix au m² ait un sens.
    """
    mutations: dict[str, list[dict]] = {}
    for row in csv.DictReader(io.StringIO(csv_text)):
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


def collecter(http: httpx.Client, quartier: dict, annees: int = 5, today: date | None = None) -> dict:
    today = today or date.today()
    adresse = os.environ.get(quartier.get("adresse_secret", ""), "").strip()
    if adresse:
        lat, lon = geocode(http, adresse)
    else:
        lat, lon = quartier["centre_defaut"]
    rayon = quartier.get("rayon_m", 600)
    toutes: list[Vente] = []
    fichiers = []
    for annee in range(today.year - annees, today.year + 1):
        url = GEO_DVF_URL.format(annee=annee, dep=quartier["departement"], insee=quartier["code_insee"])
        r = http.get(url)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        fichiers.append(url)
        toutes.extend(parse_ventes(r.text))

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
        "centre": [round(lat, 3), round(lon, 3)],  # arrondi à ~100 m pour ne pas publier l'adresse exacte
        "rayon_m": rayon,
        "derniere_vente": proches[0].date if proches else None,
        "quartier": statistiques(proches),
        "commune": statistiques(toutes),
        "ventes": [asdict(v) for v in proches[:300]],
        "sources": [{"nom": "DVF géolocalisées (Etalab / DGFiP)", "url": "https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees"}],
        "fichiers": fichiers,
        "avertissement": "Données publiées deux fois par an avec environ six mois de décalage. Ventes d'un seul logement uniquement, hors ventes sur plan (VEFA).",
    }
