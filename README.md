# Veille quartier

Appli web installable (PWA) avec des tableaux de bord de veille sur deux quartiers :
Neuilly-Plaisance (gare RER A) et Toulouse (Trois-Cocus).

- `collector/` : collecteur Python lancé chaque jour par GitHub Actions. Il lit `sources.yaml`,
  calcule les prix au m² à partir des DVF géolocalisées (téléchargées seulement quand
  data.gouv.fr publie une nouvelle livraison, en avril et en octobre) et relève les nouveaux documents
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

## Ajouter un onglet ou un placement

Les onglets hors quartiers (par ex. « Placements ») sont sous `onglets:` dans `collector/sources.yaml`.
Pour suivre un nouveau placement, copier le bloc `scpi-primopierre` et changer `id`, `titre`,
les `pages` (page de la société de gestion, flux Google Actualités
`https://news.google.com/rss/search?q=%22NOM%22&hl=fr&gl=FR&ceid=FR:fr`) et `filtre_liens`.
Pour un nouveau thème, ajouter un onglet avec ses propres sujets.

L'onglet « Énergie » trace des courbes : `collector/veille/energie.py` lit les données éCO2mix de RTE et
renvoie un sujet de type `courbes` (`unite`, `series`, `points`), affiché par `web/src/CourbesChart.tsx`.
Un autre graphe peut réutiliser ce format. Le type `puissance` (`debut`, `pas_minutes`, `valeurs`) sert
aux relevés à pas fin, affichés par `web/src/PuissanceChart.tsx`. Le type `annees` superpose des années
jour par jour (`web/src/AnneesChart.tsx`).
