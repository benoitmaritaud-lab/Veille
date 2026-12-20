# Veille quartier

Appli web installable (PWA) avec des tableaux de bord de veille sur deux quartiers :
Neuilly-Plaisance (gare RER A) et Toulouse (Trois-Cocus).

- `collector/` : collecteur Python lancé chaque jour par GitHub Actions. Il lit `sources.yaml`,
  calcule les prix au m² à partir des DVF géolocalisées et relève les nouveaux documents
  sur les pages officielles suivies. Il écrit `web/public/data/*.json`.
- `web/` : appli React + Vite, lisible hors ligne, installable sur l'écran d'accueil Android.

## En local

```sh
cd collector && python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m veille        # vraies données (accès réseau requis)
.venv/bin/python demo.py          # ou données fictives de démonstration
cd ../web && npm install && npm run dev
```

## Ajouter une source

Ajouter une page sous le sujet voulu dans `collector/sources.yaml`, avec un `filtre_liens`
(expression régulière) pour ne garder que les liens utiles.
