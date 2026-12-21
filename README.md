# FlowView · Place Publique

**Un chiffre de fréquentation fiable, tiré des webcams déjà installées, pour décider quand ouvrir, renforcer ou fermer.**

[![CI](https://github.com/Hierogifle/place-publique/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/Hierogifle/place-publique/actions/workflows/ci.yml)

Projet de Master 2 Data / IA (La Plateforme_, 2026). Client de démonstration : **le domaine skiable des Arcs** (Savoie), avec trois webcams panoramiques (Arcabulle, Grizzly, Mont-Blanc) de 12 000 à 18 000 px de large.

## Ce que fait FlowView
- **Compte les personnes zone par zone**, toutes les 5 minutes, sur chaque webcam : YOLO26s pré-entraîné, image découpée en tuiles, une personne comptée dans la zone de ses pieds.
- **Compare à l'habitude :** chaque mesure est comparée aux jours du même type (semaine, week-end ou férié, vacances scolaires en France, Belgique, Pays-Bas et Angleterre), à la même heure. Le tableau de bord donne la normale et sa fourchette : « entre 15 et 23, 8 jours sur 10 ».
- **Alerte** quand l'affluence dépasse 1,5 fois la normale, avec au moins 5 personnes de plus ; le signale aussi quand elle tombe aux 2/3 de la normale, avec au moins 5 personnes de moins.
- **La station en 3D à l'accueil :** relief, remontées, pistes et chaque caméra à sa place, colorée selon son état. Un clic ouvre la journée prévue (la normale créneau par créneau), les chiffres du jour et l'image, zoomable, avec les cadres des personnes comptées et les zones annotées. Le tableau de bord en liste est sur `/camera`.
- **Ne ment pas sur les trous :** une caméra muette donne « pas de donnée », jamais zéro.
- **Dit où il est fiable :** chaque zone a un statut mesuré, « comptée » ou « tendance » (sous-compte connu, chiffré au survol) ; une zone trop peu fiable est retirée du total.
- **Mode direct :** sur une vidéo, chaque personne est suivie tant qu'elle est dans le champ, et ses passages sur une ligne sont comptés par minute (page « En direct »). Les livecams Vagère et Arc 2000 tournent : le suivi suit le mouvement de la caméra, et chaque vue où elle s'arrête garde son propre chiffre. Une vue revue remplace son chiffre au lieu de s'y ajouter.

Ce qu'il ne fait pas : reconnaître une personne, donner des « visiteurs de la journée », agir sur les remontées. Il informe, l'humain décide.

## Résultats mesurés
Jeu de référence de 240 images annotées à la main, figé avant tout modèle. Seuils écrits et commités **avant** le premier lancement ([docs/evaluation.md](docs/evaluation.md)). Réglages choisis sur une moitié du jeu, résultats donnés sur l'autre moitié, avec l'intervalle de confiance à 95 % (bootstrap).

| Seuil | Mesure | Exigé | Baseline (YOLO26n, image entière) | **Service (YOLO26s, tuiles)** |
|---|---|---|---:|---:|
| S1 | Erreur relative médiane, images à 5 personnes ou plus | ≤ 20 % | 98,6 % | **6,2 %** [4,8 ; 8,4] |
| S2 | Erreur absolue moyenne, images à moins de 5 personnes | ≤ 1,5 | 1,27 | **0,67** [0,20 ; 1,20] |
| S3 | Biais relatif moyen | ± 10 % | −91,2 % | **−1,2 %** [−3,9 ; +1,4] |
| S4 | Erreur relative médiane, affluence haute | ≤ 25 % | 99,3 % | **5,2 %** [3,2 ; 8,6] |
| S5 | Détections en trop par image, hors exploitation | ≤ 0,5 | 0,17 | **0,26** [0,04 ; 0,52] |

- **Les 5 seuils sont tenus.** S5 frôle la limite par le haut de son intervalle (0,52).
- La baseline voit l'image entière réduite à 640 px : les skieurs y font moins d'un pixel. Les tuiles de 640 px agrandies deux fois font passer S1 de 99 % à 8 %, puis YOLO26s à 6 % ([0041](docs/decisions/0041-tuiles-agrandies-et-seuils-par-camera.md), [0044](docs/decisions/0044-comparaison-des-modeles.md), [0045](docs/decisions/0045-service-sur-yolo26s.md)).
- **Sept configurations comparées dans MLflow** (comptage, mAP, temps) : RT-DETR-l a le meilleur AP50 avec les tuiles de 1 280 px, mais compte 1,7 fois moins bien. Le mAP ne suffit pas à choisir un modèle de comptage.
- **Un modèle entraîné à 3 classes (personne, dameuse, motoneige)** remplace YOLO26s sur les webcams quand son fichier de poids est présent (il n'est pas dans ce dépôt). Sur les images de test, il trouve 88 % des personnes au lieu de 83 %, sans que le comptage s'améliore de façon démontrable ; 11 dameuses sur 23 et 3 motoneiges sur 8, avec une seule fausse alerte ([notes](docs/classes-engins.md), [notebook 05](notebooks/05_reglages_et_entrainement.ipynb)).
- **Sur processeur seul,** un cycle des 3 caméras prend 142 s sur 8 threads, pour un budget de 300 s ([notes_cpu.md](notes_cpu.md)).

## Lancer le projet depuis un clone vierge

**Avec Docker** (processeur seul ; les poids de YOLO26s sont téléchargés à la construction de l'image) :
```bash
git clone https://github.com/Hierogifle/place-publique.git
cd place-publique
docker compose up            # FlowView sur http://127.0.0.1:5000, puis « Ajouter une caméra »
```

**Avec Docker et une carte graphique NVIDIA** (nécessaire pour le direct ; Docker Desktop avec WSL 2 sous Windows, NVIDIA Container Toolkit sous Linux) :
```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up
```
La première fois, l'image se construit sur place (12,4 Go, contre 2,6 Go sans carte graphique). Mesures : [notes_cpu.md](notes_cpu.md#5-dans-docker-avec-une-carte-graphique).
Après une mise à jour du code, ajouter `--build` à la commande pour reconstruire l'image.

**Notre modèle à 3 classes dans Docker** (personne, dameuse, motoneige) : déposer `yolo26s-flowview.pt` dans le dossier `models/` avant de lancer Docker, qui le lit sur la machine. Ce fichier n'est ni dans Git ni dans l'image publiée. Sans lui, le service tourne avec le YOLO26s d'origine, qui ne reconnaît ni les dameuses ni les motoneiges.

**Sans Docker** (Python 3.11 ou plus ; carte graphique utilisée si PyTorch la voit) :
```bash
python -m venv .venv
source .venv/bin/activate    # Windows : .venv\Scripts\activate
pip install -r requirements.txt -r requirements-ml.txt
python -m app                # http://127.0.0.1:5000 ; les poids sont téléchargés au premier comptage
```

**Réglages** (variables d'environnement, toutes facultatives) :

| Variable | Rôle | Par défaut |
|---|---|---|
| `FLOWVIEW_HOST`, `FLOWVIEW_PORT` | Où le service écoute | `127.0.0.1`, `5000` |
| `FLOWVIEW_DATA` | Dossier de la base SQLite et des images de la journée | `data/app` |
| `FLOWVIEW_PASSWORD` | Mot de passe demandé sur chaque page, à fixer soi-même avant d'exposer le service | aucun |
| `FLOWVIEW_ALLOW_LOCAL` | `1` pour autoriser une caméra à une adresse locale (démo seulement) | `0` |
| `FLOWVIEW_LIVECAMS` | Mode direct : livecams de la station à suivre (`vagere`, `arc-2000`, `varet`), diffusées sur YouTube (fiche 0054) ; vide pour aucune | `vagere,arc-2000` |
| `FLOWVIEW_LIVECAM_INPUT` | D'où viennent les images des livecams. `onglet` : votre navigateur lit le direct et la page « En direct » envoie les images de l'onglet que vous partagez (YouTube refuse le flux au service depuis le 18/12/2026 ; il faut être connecté à YouTube dans le navigateur). `serveur` : le service lit le flux avec yt-dlp | `onglet` |
| `FLOWVIEW_VIDEO` | Mode direct : une source de plus, fichier vidéo rejoué en boucle ou flux RTSP / HLS | aucun |
| `FLOWVIEW_LINE` | Mode direct : ligne de comptage, en fractions de l'image `x0,y0,x1,y1` | `0.05,0.6,0.95,0.6` |

**Tests :**
```bash
pip install -r requirements.txt -r requirements-dev.txt pytest
pytest -q                    # 125 tests, sans modèle ni image
```

**Ce qui demande les images de référence.** Les images des webcams ne sont pas dans le dépôt (droits, [fiche 0021](docs/decisions/0021-webcams-usage-pedagogique-sans-autorisation.md)) ; la vérité terrain l'est (`data/reference/ground_truth.csv`). Avec les images dans `data/reference/images/` :
- `python scripts/demo.py` : la démo du palier 2 en une commande (webcam simulée, service, coupure de la source) ; détails dans [docs/palier-2.md](docs/palier-2.md) ;
- les notebooks `01_baseline`, `02_statistiques` et `03_comparaison_modeles`, qui se rejouent à l'identique.

Les notebooks `04_rectangles_et_metriques` et `05_reglages_et_entrainement` se lisent ici avec leurs résultats ; les rejouer demande aussi les sorties des modèles et des entraînements (`data/reference/baseline/`, hors Git).

## Comment ça marche
```
webcam ─► planificateur (toutes les 5 min, 3 essais) ─► tuiles 640 px ×2 ─► YOLO26s ─► pieds dans les zones
       ─► SQLite (mesures, « pas de donnée ») ─► normale du même type de jour ─► tableau de bord et alerte
```
Un seul processus Python : Flask et waitress pour le front et l'API, APScheduler pour les mesures, SQLite en mode WAL. Le détail, la production proposée (un boîtier par station, un centre commun), le passage à l'échelle et le suivi de la dérive : [architecture.md](architecture.md).

**API d'inférence :** `POST /api/infer` avec une image dans le champ `image` renvoie les comptes par classe et par zone, et l'image annotée.

## Données et vie privée
- **Images analysées gardées 24 heures, sans flou, puis effacées ;** les décomptes restent. La station possède ses images et elle seule les traite ([fiche 0046](docs/decisions/0046-images-de-la-journee-sans-flou.md)).
- **L'image en pleine résolution n'est jamais écrite.** Le mode direct n'écrit aucune image et ne garde aucun numéro de suivi : seulement des totaux par minute.
- **Aucune image de webcam dans ce dépôt public**, ni dans les notebooks.
- RGPD, analyse d'impact simplifiée, AI Act (risque minimal), licences : [conformite.md](conformite.md).

## Limites connues
- **Les petits skieurs lointains** restent le point faible : la zone A2 (télésiège Arcabulle) sous-compte de 27 % et A3 de 18 %, affichées en « tendance » ; G3 est retirée du total.
- **Le jeu de référence est petit** (240 images, une saison) : S2 et S5 ont des intervalles larges.
- **Le mode direct** est vérifié sur un panoramique d'image réelle (8 passages sur 8), pas encore sur une vraie vidéo de station.
- **La normale** a besoin d'au moins 3 jours du même type ; avant, elle compare à tous les jours.
- **Pas de comptes utilisateurs :** un seul mot de passe, et le service reste sur la machine par défaut.

## Organisation du dépôt
```
app/              service : inférence, base SQLite, planification, normale, mode direct, front Flask
flowview/         comptage, zones, suivi vidéo, évaluation, statistiques, cartes de qualité
configs/          réglages du détecteur, zones par caméra, vacances scolaires
notebooks/        01_baseline, 02_statistiques, 03_comparaison_modeles (MLflow),
                  04_rectangles_et_metriques, 05_reglages_et_entrainement (Optuna)
scripts/          démo, rejeu d'une webcam, génération des notebooks, banc d'essai processeur
tests/            tests unitaires (pytest)
data/reference/   plan de tirage, vérité terrain, manifeste (les images ne sont pas versionnées)
docs/             plan, décisions, journal, évaluation, carnets des paliers, sources
.agents/          direction artistique (design.md validé)
.github/          CI (lint, tests, image Docker) et publication de l'image
```

## Documents clés
| Document | Pour quoi |
|---|---|
| [docs/evaluation.md](docs/evaluation.md) | Les seuils S1 à S5, écrits avant les résultats |
| [docs/point-avancement.md](docs/point-avancement.md) | Où en est chaque palier, ce qui reste |
| [docs/decisions/](docs/decisions/README.md) | Chaque choix et sa justification (49 fiches) |
| [docs/journal.md](docs/journal.md) | Les points d'étape |
| [veille.md](veille.md) | La veille technique (8 questions) |
| [conformite.md](conformite.md) | RGPD, AI Act, licences, droits sur les images |
| [architecture.md](architecture.md) | Ce qui tourne, la production, la dérive |
| [notes_cpu.md](notes_cpu.md) | Faire tourner le projet sans carte graphique, et ce que ça coûte |
| [docs/sujet-recap.md](docs/sujet-recap.md) | Le sujet en une page |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Branches, PR, commits, déploiement |

## Équipe
Romuald et Olivier.

## Données et crédits
- Modèle : Ultralytics YOLO26s, pré-entraîné sur COCO, sous licence AGPL-3.0.
- Webcams : domaine skiable des Arcs ; images utilisées pour le projet d'école, non redistribuées (`docs/sources.md`).
- Vacances scolaires : Éducation nationale, Fédération Wallonie-Bruxelles, Vlaanderen, Rijksoverheid, Surrey County Council (`configs/vacances_scolaires.json`).
- Remontées mécaniques et pistes : © contributeurs [OpenStreetMap](https://www.openstreetmap.org/copyright), licence ODbL.
- Photos d'illustration des maquettes : Unsplash et Wikimedia (auteurs crédités dans les planches de `.agents/`).

*Licence du code : à définir, compatible avec l'AGPL-3.0 d'Ultralytics YOLO (voir `conformite.md` § 7).*
