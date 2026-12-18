# velov-lyon

Calculateur d'itinéraire TCL + Vélo'v à Lyon.

Choisis une adresse de départ et d'arrivée : la page compare le trajet en
transports en commun (métro, tram, funiculaire, bus), à Vélo'v, avec ton propre
vélo, et le meilleur mélange des deux (par ex. Vélo'v jusqu'au métro, puis métro).

Tout tourne dans le navigateur : pas de serveur, pas de compte, pas de clé d'API.

## Lancer en local

Les données sont chargées avec `fetch`, donc il faut un petit serveur web
(ouvrir `index.html` en double-cliquant ne marche pas) :

```bash
python3 -m http.server 8000
# puis ouvrir http://localhost:8000
```

Dans VS Code, l'extension « Live Server » fait la même chose.

## Organisation

| Fichier | Rôle |
| --- | --- |
| `index.html` | La page : interface, carte SVG, chargement des données |
| `router.js` | Calcul des itinéraires TCL + Vélo'v (modèle par fréquences) |
| `road.js` | Graphe des rues pour les trajets à vélo et à pied |
| `data.json` | Arrêts et lignes TCL, stations Vélo'v, fond de carte (eau, communes) |
| `road.json` | Graphe des rues + distances vélo précalculées entre stations Vélo'v |
| `adresses.json` | ~200 000 adresses de la Métropole pour la recherche |
| `scripts/` | Scripts Python qui génèrent les trois fichiers JSON |

### Régénérer les données

Les scripts lisent des exports GeoJSON du WFS Grand Lyon déposés dans
`/tmp/dl/` et écrivent dans `/tmp/out/` (chemins en dur en haut de chaque
script, à adapter) :

1. `scripts/prep.py` → `data.json` (arrêts, lignes, Vélo'v, fond de carte)
2. `scripts/prep2.py` → `road.json` (a besoin de `data.json`)
3. `scripts/prep3.py` → `adresses.json`

## Sources de données

Toutes viennent de [data.grandlyon.com](https://data.grandlyon.com) (WFS) :

- TCL : `sytral:tcl_sytral.tclarret`, `tcllignemf_2_0_0`, `tcllignetram_2_0_0`, `tcllignebus_2_0_0`
- Vélo'v : `metropole-de-lyon:jcd_jcdecaux.jcdvelov`
- Rues : `adr_voie_lieu.adrlineairevoie` ; aménagements cyclables : `pvo_patrimoine_voirie.pvoamenagementcyclable`
- Adresses : `adr_voie_lieu.adradresse` ; communes : `adr_voie_lieu.adrcommunes_2024`
- Fond de carte (eau) : `fpc_fond_plan_communaut.fpcplandeau`

## App iOS (.ipa)

Le workflow `.github/workflows/ios-ipa.yml` emballe la page web dans une app
iOS avec [Capacitor](https://capacitorjs.com) et la compile sur un Mac de
GitHub Actions. Le dossier `ios/` n'est pas dans le repo : il est régénéré à
chaque build.

- **Où trouver le .ipa** : onglet *Actions* → dernier run « Build iOS » →
  section *Artifacts* → `velov-lyon-ipa` (un .zip qui contient le .ipa).
  Après chaque push sur `main`, il est aussi dans la Release `latest-ipa`.
- **Le .ipa n'est pas signé** (pas de compte Apple Developer). Pour l'installer
  sur ton iPhone, utilise Sideloadly ou AltStore avec ton identifiant Apple
  gratuit : ils le signent pour toi. L'app expire au bout de 7 jours, il suffit
  de la réinstaller (AltStore peut le faire tout seul).
- Lancer le build à la main : *Actions* → « Build iOS » → *Run workflow*.

## Limites actuelles

- **Pas d'horaires réels** : le fichier GTFS des TCL demande un compte Grand Lyon.
  Le calcul utilise une vitesse moyenne par mode et une attente égale à la
  moitié de l'intervalle entre deux passages.
- **Vélo'v pas en temps réel** : la disponibilité des vélos et des places est
  une photo figée dans `data.json` (date affichée dans la page).
- **Vélo simplifié** : pas de sens uniques ni de pente ; les pistes cyclables
  sont favorisées (coût ×0,8 à ×0,85).

## Mettre en ligne avec GitHub Pages

Settings → Pages → *Deploy from a branch* → branche `main`, dossier `/ (root)`.
Le site sera servi sur `https://arnaud667.github.io/velov-lyon/`. Une fois en
ligne, la page pourra interroger directement l'API Vélo'v de Grand Lyon pour
afficher la disponibilité en temps réel (prochaine étape).

## Installer sur iPhone sans sideloading (web app)

1. Activer GitHub Pages : Settings › Pages › Source « Deploy from a branch », branche `main`, dossier `/ (root)`.
2. Sur l'iPhone, ouvrir https://arnaud667.github.io/velov-lyon/ dans Safari.
3. Partager › « Sur l'écran d'accueil ». L'app s'ouvre en plein écran, sans expiration ni Apple ID.
