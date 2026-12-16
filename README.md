# FlowView · Place Publique

**Un chiffre de fréquentation fiable, tiré des webcams déjà installées, pour décider quand ouvrir, renforcer ou fermer.**

[![CI](https://github.com/Hierogifle/place-publique/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/Hierogifle/place-publique/actions/workflows/ci.yml)

Projet de Master 2 Data / IA (La Plateforme_, 2026). FlowView compte les personnes visibles sur des webcams publiques à intervalle régulier, stocke les décomptes et les montre dans une application web avec la normale de l'heure, les alertes et une maquette 3D de la station. Client de démonstration : **le domaine skiable des Arcs** (Savoie).

> **Statut : lancement (J1).** La direction artistique, le plan et l'organisation du dépôt sont posés ; le code arrive avec le palier 1. Soutenance le 15 décembre 2026.

## Ce que FlowView promet (et ce qu'il ne promet pas)
- Une **occupation** à l'instant de la mesure, avec sa **fourchette** (« 55 ± 7 personnes »), comparée à **la normale de cette heure**.
- **« Pas de donnée »** quand une caméra ne répond pas, jamais un zéro trompeur.
- **Images gardées 24 heures, sans flou, puis effacées** : la station possède ses images et elle seule les traite ; les décomptes restent (fiche 0046, `conformite.md`).
- Pas de « visiteurs de la journée » ni de flux d'entrées / sorties : une image toutes les 5 minutes ne le permet pas.

## Démarrer
```bash
docker compose up                 # FlowView sur http://127.0.0.1:5000, puis « Ajouter une caméra »
python scripts/demo.py            # la démo du palier 2 en une commande (webcam simulée + service)
```
Détails, options et démo avec Docker : [docs/palier-2.md](docs/palier-2.md). La baseline du palier 1 : `notebooks/01_baseline.ipynb` (vérité terrain : `data/reference/ground_truth.csv`) ; les statistiques : `notebooks/02_statistiques.ipynb` ; la comparaison des modèles, suivie dans MLflow : `notebooks/03_comparaison_modeles.ipynb`. Sans carte graphique : [notes_cpu.md](notes_cpu.md). Tests : `pytest -q`.

## Organisation du dépôt
```
.agents/          direction artistique (brand, stratégie, design.md validé, maquettes)
.github/          CI (tests, build Docker) et CD (image sur ghcr.io)
docs/             plan, décisions, journal, idées, fiche stations, récap du sujet
sujet/            énoncé et support du kick-off
veille.md         veille technique (8 questions)
CONTRIBUTING.md   comment on travaille à deux (branches, PR, commits, déploiement)
app/              service : inférence, base SQLite, planification, front Flask
flowview/         comptage, zones, pré-annotation, évaluation
notebooks/        01_baseline.ipynb (étapes 1.5 à 1.7)
scripts/          démo en une commande, rejeu d'une webcam, génération du notebook
tests/            tests unitaires (pytest)
```
Dockerfile, docker-compose.yml : le service en conteneur (profil `demo` : avec la webcam simulée).
`conformite.md` : RGPD, analyse d'impact simplifiée, AI Act, licences, droits sur les images (images analysées gardées 24 h, sans flou : fiche 0046). 
`architecture.md` : ce qui tourne, la production proposée (un boîtier par station, un centre commun), le passage à l'échelle, le suivi de la dérive et le ré-entraînement (fiche 0047).

## Documents clés
| Document | Pour quoi |
|---|---|
| [docs/sujet-recap.md](docs/sujet-recap.md) | Le sujet en une page : obligations, options, contradictions démêlées |
| [docs/plan.md](docs/plan.md) | Le plan d'attaque J1 → J15, la répartition, les risques |
| [docs/stations.md](docs/stations.md) | Tout savoir sur Les Arcs, Brides-les-Bains et la station de test |
| [docs/decisions/](docs/decisions/README.md) | Chaque choix et sa justification |
| [docs/journal.md](docs/journal.md) | Les points d'étape |
| [docs/idees.md](docs/idees.md) | Les idées produit, triées par faisabilité |
| [.agents/design.md](.agents/design.md) | Le système visuel validé (couleurs, polices, écran, états, vocabulaire) |
| [veille.md](veille.md) | La veille technique |

## Équipe
Romuald et Olivier.

## Données et crédits
- Remontées mécaniques et pistes : © contributeurs [OpenStreetMap](https://www.openstreetmap.org/copyright), licence ODbL.
- Relief : tuiles Terrarium (AWS Open Data).
- Photos d'illustration : Unsplash (auteurs crédités dans les maquettes).
- Aucune image brute de webcam n'est versionnée.

*Licence du code : à définir, compatible avec l'AGPL-3.0 d'Ultralytics YOLO (voir `conformite.md` § 7).*
