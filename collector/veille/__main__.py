"""Point d'entrée : python -m veille [--sortie DOSSIER]."""
from __future__ import annotations

import argparse
import json
import traceback
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import dvf, energie, pages
from .http import client

ICI = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ICI / "sources.yaml"))
    ap.add_argument("--sortie", default=str(ICI.parent / "web" / "public" / "data"))
    ap.add_argument("--etat", default=str(ICI / "etat.json"))
    ap.add_argument("--seulement", help="id de l'onglet à traiter")
    args = ap.parse_args()

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    etat_path = Path(args.etat)
    etat = json.loads(etat_path.read_text()) if etat_path.exists() else {}
    maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")

    index = {"genere_le": maintenant, "quartiers": []}
    with client() as http:
        communes = {q["code_insee"] for q in config.get("quartiers", []) if any(s["type"] == "dvf" for s in q["sujets"])}
        livraison = dvf.Livraison(http, communes)
        # « quartiers » : veille locale (DVF + pages) ; « onglets » : autres thèmes (placements…).
        for q in config.get("quartiers", []) + config.get("onglets", []):
            if args.seulement and q["id"] != args.seulement:
                continue
            sujets_out = []
            fichier = sortie / f"{q['id']}.json"
            publies = {x["id"]: x for x in json.loads(fichier.read_text(encoding="utf-8"))["sujets"]} if fichier.exists() else {}
            for s in q["sujets"]:
                cle = f"{q['id']}/{s['id']}"
                base = {"id": s["id"], "titre": s["titre"], "mis_a_jour": maintenant}
                try:
                    if s["type"] == "dvf":
                        data = dvf.collecter(http, q, livraison, publies.get(s["id"]))
                    elif s["type"] == "eco2mix":
                        data = energie.collecter_fiable(energie.collecter, http, publies.get(s["id"]))
                    elif s["type"] == "nucleaire-annees":
                        data = energie.collecter_fiable(energie.collecter_nucleaire_annees, http, publies.get(s["id"]))
                    elif s["type"] == "eco2mix-puissance":
                        data = energie.collecter_fiable(energie.collecter_puissance, http, publies.get(s["id"]))
                    else:
                        data = pages.collecter(http, s, etat.setdefault(cle, {}))
                    sujets_out.append({**base, **data, "statut": "ok" if not data.get("erreurs") else "partiel"})
                except Exception as e:  # une source cassée ne bloque pas les autres
                    traceback.print_exc()
                    sujets_out.append({**base, "type": s["type"], "statut": "erreur", "erreur": f"{e.__class__.__name__}: {e}"[:300]})
                print(f"{cle}: {sujets_out[-1]['statut']}")
            fichier.write_text(
                json.dumps({"id": q["id"], "nom": q["nom"], "genere_le": maintenant, "sujets": sujets_out}, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            index["quartiers"].append({"id": q["id"], "nom": q["nom"]})

    (sortie / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    etat_path.write_text(json.dumps(etat, ensure_ascii=False, indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
