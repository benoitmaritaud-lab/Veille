"""Génère des données de DÉMONSTRATION (fictives) pour développer l'interface hors ligne.

Usage : python demo.py  → écrit web/public/data/ avec "demo": true.
Les vraies données viennent de `python -m veille`.
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

SORTIE = Path(__file__).resolve().parent.parent / "web" / "public" / "data"
QUARTIERS = [
    ("neuilly-plaisance", "Neuilly-Plaisance", (48.8627, 2.5086), 4800, 4300),
    ("toulouse-trois-cocus", "Toulouse · Trois-Cocus", (43.6383, 1.4448), 3300, 3700),
]


def ventes(centre, base_app, base_mai, rnd):
    out = []
    for k in range(120):
        t = "Maison" if rnd.random() < 0.3 else "Appartement"
        d = date(2021, 7, 1) + timedelta(days=rnd.randint(0, 1600))
        surf = rnd.randint(25, 90) if t == "Appartement" else rnd.randint(70, 140)
        m2 = round((base_app if t == "Appartement" else base_mai) * (1 + (d.year - 2021) * 0.01) * rnd.uniform(0.8, 1.2))
        out.append({"id": f"demo-{k}", "date": d.isoformat(), "type": t, "surface": surf, "pieces": max(1, surf // 22),
                    "prix": m2 * surf, "prix_m2": m2, "adresse": "Adresse fictive",
                    "lat": centre[0] + rnd.uniform(-0.004, 0.004), "lon": centre[1] + rnd.uniform(-0.005, 0.005),
                    "distance_m": rnd.randint(20, 600)})
    return sorted(out, key=lambda v: v["date"], reverse=True)


def stats(vs):
    import statistics
    res = {}
    for t in ("Appartement", "Maison"):
        x = [v for v in vs if v["type"] == t]
        sem = {}
        for v in x:
            sem.setdefault(f"{v['date'][:4]}-S{1 if int(v['date'][5:7]) <= 6 else 2}", []).append(v["prix_m2"])
        res[t] = {"nombre": len(x), "mediane_m2": round(statistics.median([v["prix_m2"] for v in x])),
                  "par_semestre": [{"periode": p, "mediane_m2": round(statistics.median(sem[p])), "nombre": len(sem[p])} for p in sorted(sem)]}
    return res


def main():
    rnd = random.Random(1)
    SORTIE.mkdir(parents=True, exist_ok=True)
    now = "2026-12-20T06:00:00+00:00"
    for qid, nom, centre, a, m in QUARTIERS:
        vs = ventes(centre, a, m, rnd)
        doc = {"id": qid, "nom": nom, "genere_le": now, "demo": True, "sujets": [
            {"id": "dvf", "titre": "Prix au m² (DVF)", "type": "dvf", "statut": "ok", "mis_a_jour": now,
             "centre": list(centre), "rayon_m": 600, "derniere_vente": vs[0]["date"], "quartier": stats(vs), "commune": stats(vs),
             "ventes": vs, "sources": [{"nom": "DVF géolocalisées", "url": "https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees"}],
             "avertissement": "Démonstration : ventes fictives."},
            {"id": "conseils", "titre": "Conseils (démonstration)", "type": "pages", "statut": "ok", "mis_a_jour": now,
             "pages": [{"nom": "Page d'exemple", "url": "https://example.org", "titre": "Exemple", "modifiee_le": "2026-12-15"}],
             "items": [{"titre": "Ordre du jour fictif", "url": "https://example.org/a.pdf", "pdf": True, "source": "Page d'exemple", "vu_le": "2026-12-15", "nouveau": True},
                       {"titre": "Compte rendu fictif", "url": "https://example.org/b.pdf", "pdf": True, "source": "Page d'exemple", "vu_le": None, "nouveau": False}],
             "erreurs": []},
        ]}
        (SORTIE / f"{qid}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    (SORTIE / "index.json").write_text(json.dumps({"genere_le": now, "demo": True, "quartiers": [{"id": q[0], "nom": q[1]} for q in QUARTIERS]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
