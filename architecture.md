# Architecture : aujourd'hui, en production, et le suivi de la dérive

*Version 1.1 · 2026-12-16 · fiches [0047](docs/decisions/0047-architecture-de-production.md) et [0049](docs/decisions/0049-suivi-des-personnes-sur-video.md) (mode direct, § 1). L'énoncé demande cette partie « sur le papier » : une architecture qui passe à l'échelle (cloud ou edge) et le suivi de la dérive. Le § 1 décrit ce qui tourne. Le § 2, la production en edge, est **validé par Romuald**. Les §§ 3 à 5 sont **proposés par l'agent**. ✅ = mesuré ou vérifié dans le code ; 🔎 = estimé.*

## 1. Ce qui tourne aujourd'hui

```mermaid
flowchart LR
  W["Webcam de la station<br/>(image JPEG publique)"] -->|"toutes les 5 min<br/>3 essais, sinon « pas de donnée »"| S
  subgraph C["Conteneur Docker · un processus Python · processeur seul"]
    S["Planificateur<br/>APScheduler, un job par caméra"] --> I["Inférence<br/>tuiles 640 px agrandies ×2<br/>YOLO26s, une image à la fois"]
    I --> K["Comptage<br/>pieds dans les zones,<br/>seuil par caméra"]
    K --> DB[("SQLite (WAL)<br/>caméras, mesures")]
    K --> M["Images annotées<br/>2 400 px, gardées 24 h"]
    F["Flask + waitress<br/>station 3D, tableau de bord, API"] --> DB
    F --> M
    L["Mode direct<br/>suivi + ligne de comptage,<br/>suit la caméra qui tourne,<br/>un chiffre par vue,<br/>son propre modèle"] -->|"totaux par minute,<br/>arrêts par vue"| DB
    L -->|"image analysée, en mémoire"| F
  end
  Y["Livecams Vagère, Arc 2000, Varet<br/>YouTube, lues par le navigateur<br/>de l'exploitant (onglet partagé)<br/>FLOWVIEW_LIVECAMS"] -->|"images de l'onglet,<br/>en mémoire"| L
  V["Vidéo ou flux RTSP<br/>FLOWVIEW_VIDEO"] --> L
  U["Exploitant<br/>navigateur"] -->|"127.0.0.1:5000<br/>mot de passe si exposé"| F
```

| Brique | Choix | Où | Pourquoi |
|---|---|---|---|
| Capture | Une image JPEG par caméra, toutes les 5 min (réglable). 3 essais, puis une mesure « pas de donnée », jamais un zéro | `app/service.py` (`fetch`, `measure`) | Une occupation change à l'échelle de quelques minutes : un relevé périodique suffit (veille Q4, fiche 0019) |
| Inférence | YOLO26s, tuiles de 640 px agrandies deux fois, seulement celles qui touchent une zone ; un verrou fait passer une image à la fois | `app/inference.py` (`Detector`) | Meilleur compromis mesuré entre comptage et coût (fiches 0041, 0044 et 0045) |
| Comptage | Une personne compte dans la zone de ses pieds, avec une marge d'une personne ; seuil par caméra, plus haut hors des heures d'ouverture | `app/inference.py` (`count`), `configs/` | Fiches 0032, 0041 et 0042 |
| Stockage | SQLite en mode WAL : un seul écrivain (le planificateur), des lecteurs (Flask) | `app/db.py` | Un fichier, aucun serveur ; suffisant pour une station (veille Q4) |
| Images | Image annotée réduite à 2 400 px, sans flou, effacée après 24 h ; la pleine résolution n'est jamais écrite | `app/service.py` (`purge_images`) | Fiche 0046 et `conformite.md` |
| Front et API | Flask, servi par waitress (12 threads) ; `/api/infer` reçoit une image et renvoie les décomptes | `app/__init__.py`, `app/__main__.py` | Énoncé ; waitress tourne aussi sous Windows |
| Accueil 3D | La maquette de la fiche 0015 sur les vraies mesures : three.js, relief Terrarium, remontées et pistes OpenStreetMap ; alertes au-dessus et en dessous de la normale ; journée prévue ; image zoomable, cadres et zones dessinés par-dessus | `app/station.py`, `app/static/js/station.js`, `viewer.js` | Fiche 0055 |
| Mode direct | Une vidéo ou un flux autorisé ; chaque personne suivie tant qu'elle est dans le champ ; passages comptés sur une ligne ; images sautées si le modèle est en retard ; seuls les totaux par minute et les arrêts par vue sont écrits. Sur une caméra qui tourne : les suivis glissent avec l'image, et chaque vue garde le chiffre de son dernier arrêt | `flowview/track.py`, `app/live.py` | Fiches 0049, 0054 et 0056 ; le mode direct de la veille Q4, pour un passage étroit (entrée d'une remontée) |
| Livraison | GitHub Actions : lint, tests, construction de l'image sur `dev` et `main` ; image publiée sur ghcr.io depuis `main` | `.github/workflows/` | Fiche 0017 |
| Démo | Profil Compose `demo` : une webcam simulée rejoue les images de référence | `docker-compose.yml`, `scripts/replay.py` | Fiche 0040 |

**Coût mesuré ✅** (chemin du service, i7-13620H, YOLO26s, `notes_cpu.md`) : un cycle des 3 caméras prend **142 s sur 8 threads** et **189 s sur 2**, pour un budget de 300 s. Sur un seul cœur, il faut 365 s : le cycle ne tient plus.

**Limites de cette version**
- **Un seul processus** porte le planificateur, l'inférence et le front. Un pic de calcul ralentit les pages ; un plantage arrête tout. `restart: unless-stopped` relance le conteneur.
- **Aucune mesure de santé :** rien ne prévient si un cycle dépasse son budget, alors que YOLO26s en utilise déjà 47 %.
- **Les confiances des détections ne sont pas gardées** : la base n'a que des totaux. Le premier signal de dérive demandé par l'énoncé (§ 4) n'est donc pas encore calculable.

## 2. En production : un boîtier par station, un centre commun *(proposé par l'agent, validé par Romuald)*

**Le choix : l'inférence en edge, dans chaque station ; le cloud ne reçoit que des chiffres.**

```mermaid
flowchart TB
  subgraph ST["Station A (réseau de la station)"]
    CAM["Webcams<br/>de la station"] --> E["Boîtier FlowView<br/>mini-PC 4 cœurs ou plus, Docker<br/>planificateur + inférence + tableau de bord"]
    E --> L[("SQLite local<br/>mesures")]
    E --> IM["Images 24 h<br/>(ne quittent pas la station)"]
    OP["Exploitants<br/>de la station"] -->|"HTTPS, comptes"| E
  end
  ST2["Station B, C…<br/>même boîtier"]
  E -->|"décomptes, signaux de dérive<br/>(pas d'image)"| HUB
  ST2 -->|"décomptes, signaux"| HUB
  subgraph HUB["Centre FlowView (cloud)"]
    API["API d'ingestion"] --> TS[("PostgreSQL + TimescaleDB<br/>séries de toutes les stations")]
    TS --> DR["Suivi de dérive<br/>tâche quotidienne"]
    DR --> ML["MLflow<br/>signaux, runs, registre de modèles"]
    ML -->|"nouveau modèle validé"| REG["Registre d'images Docker<br/>ghcr.io"]
  end
  REG -->|"mise à jour signée,<br/>déploiement progressif"| E
  REG --> ST2
```

**Pourquoi l'edge plutôt que tout dans le cloud**

| Critère | Edge (un boîtier par station) | Tout dans le cloud |
|---|---|---|
| Vie privée | Les images restent chez la station, propriétaire et seule responsable (fiche 0046). Le centre ne voit que des chiffres | Les images de toutes les stations transitent et sont stockées chez FlowView, qui devient bien plus exposé |
| Coût de calcul | Mesuré ✅ : un mini-PC de 4 cœurs tient 3 caméras panoramiques en 173 s par cycle de 300 s | Un serveur GPU mutualisé : environ 9 s par image dans l'évaluation (RTX 5060), soit de l'ordre de 30 caméras par carte toutes les 5 min 🔎 (calcul fait à partir de la mesure, sans test de charge) |
| Panne réseau | Le comptage continue en local ; les chiffres partent quand le lien revient | Plus de comptage du tout |
| Bande passante | Quelques Ko de chiffres par mesure | Une image de 2 à 10 Mo par caméra toutes les 5 min 🔎 (taille d'un JPEG en pleine résolution, non mesurée) |
| Déploiement | Un boîtier à installer et à mettre à jour à distance | Rien à installer |

**Dimensionner un boîtier** (à partir des mesures ✅, 5 min entre deux relevés) :

| Processeur du boîtier | Panoramas comme ceux des Arcs, avec YOLO26s | Avec YOLO26n |
|---|---|---|
| 2 cœurs | 3 caméras (189 s par cycle) | environ 11 🔎 |
| 4 cœurs | 3 caméras avec 42 % de marge (173 s) ; 5 au plus 🔎 | environ 14 🔎 |
| 8 threads | 6 au plus 🔎 (47 s par caméra) | environ 16 🔎 |

Le temps dépend surtout du nombre de tuiles, donc de la surface des zones : Arcabulle coûte presque trois fois Grizzly. Au-delà, on relève moins souvent, on revient à YOLO26n, ou on ajoute un petit GPU (une Jetson, par exemple 🔎).

## 3. Passer à l'échelle dans un boîtier, puis au centre *(proposé par l'agent)*

| Étape | Quand | Changement | Ce qu'il règle |
|---|---|---|---|
| 1. Séparer le front et le travail | Dès la mise en production | Deux processus : `web` (gunicorn, plusieurs workers, derrière Nginx en HTTPS) et `worker` (planificateur et inférence, un seul exemplaire) | Les pages ne ralentissent plus pendant le calcul. Le planificateur ne doit jamais tourner dans chaque worker gunicorn : sinon chaque caméra serait relevée plusieurs fois (veille Q4) |
| 2. Mesurer la santé | Dès la mise en production | Route `/healthz` ; durée de chaque cycle comparée à l'intervalle ; part de « pas de donnée » ; alerte si un cycle dépasse 80 % de son budget | On sait qu'un boîtier sature avant que les courbes ne se creusent |
| 3. Plusieurs workers d'inférence | Plus de 6 caméras panoramiques par boîtier | Une file de tâches (Redis et RQ, ou RabbitMQ) entre le planificateur et des workers d'inférence, un par cœur ou par GPU | Le débit croît avec le nombre de workers ; une tâche perdue est rejouée |
| 4. Base partagée | Plusieurs écrivains, ou plusieurs boîtiers sur un site | PostgreSQL avec TimescaleDB à la place de SQLite (même schéma : caméras, mesures horodatées en UTC) | SQLite n'accepte qu'un écrivain à la fois ✅ (veille Q4) |
| 5. Centre multi-stations | Plusieurs clients | Ingestion des chiffres, séries par station, suivi de dérive, registre de modèles (§ 2) | Comparer les stations, détecter une dérive commune, publier un modèle pour tous |

**Tolérance aux pannes, déjà en place ✅ :**
- une caméra muette n'en bloque pas d'autres ;
- un échec devient « pas de donnée », jamais zéro ;
- un relevé en retard n'est pas doublé (`coalesce`, `max_instances = 1`) ;
- le conteneur redémarre seul.

## 4. Suivre la dérive *(proposé par l'agent)*

**Deux dérives** (veille Q6) :
- **dérive des données :** les images changent, alors que le modèle reste le même ;
- **dérive du concept :** la bonne réponse change pour une même image.

**En production, on n'a pas la vérité terrain.** On surveille donc des signaux indirects, qui donnent l'alarme, et seule une erreur mesurée sur un échantillon recompté décide. Ce sont les deux voies du schéma ci-dessous.

```mermaid
flowchart LR
  subgraph B["Boîtier, à chaque mesure"]
    M["Mesure"] --> SIG["Résumé des confiances<br/>total, « pas de donnée »<br/>luminosité, netteté"]
  end
  SIG --> D["Centre, chaque nuit<br/>comparaison à la référence<br/>de la caméra"]
  D -->|"signal anormal<br/>3 jours de suite"| T["Ticket : recompter<br/>20 images de la caméra"]
  FB["Bouton « ce chiffre<br/>me paraît faux »"] --> T
  MOIS["Chaque mois :<br/>20 images par caméra"] --> T
  T --> A["Annotation dans CVAT<br/>pré-annotée par le modèle"]
  A --> ERR["Erreur mesurée<br/>S1 à S5 et statut des zones"]
  ERR -->|"seuil tenu"| OK["Rien à faire<br/>(ou statut de zone mis à jour)"]
  ERR -->|"seuil dépassé"| RE["Ré-entraînement (§ 5)"]
```

**Les signaux**, ceux de l'énoncé en premier :

| Signal | Calcul | Seuil proposé 🔎 (à caler sur un mois de service) | Ce qu'il révèle | Dans le code aujourd'hui |
|---|---|---|---|---|
| **Distribution des confiances** | Par mesure : médiane des confiances et part des boîtes juste au-dessus du seuil. Chaque nuit : test de Kolmogorov-Smirnov contre les 4 dernières semaines de la même caméra | Médiane en baisse de plus de 15 %, ou test significatif, 3 jours de suite | Images moins lisibles : brouillard, neige sur l'objectif, nouvel éclairage | ❌ à ajouter : deux colonnes dans `measures` |
| **Taux de détection par heure, comparé à l'historique** | Compte de chaque heure contre la médiane de la même heure les jours précédents, déjà calculée pour l'alerte (`normal_of`) ; puis écart moyen sur la journée | Écart de plus de 3 écarts-types sur une journée entière, hors événement connu | Une panne silencieuse ou un vrai changement de fréquentation (à départager à l'œil, avec l'image) | ✅ la normale par heure existe ; le suivi sur plusieurs jours est à ajouter |
| **Retour des utilisateurs** | Bouton « ce chiffre me paraît faux » sur le tableau de bord, avec la mesure concernée ; l'image est disponible 24 h pour vérifier | Plus de 3 signalements par semaine sur une caméra | Le signal le plus direct | ❌ à ajouter |
| Part de « pas de donnée » | Mesures en échec sur mesures prévues | Plus de 10 % sur une journée | Un problème de capture, pas de modèle : ne pas ré-entraîner | ✅ calculable depuis la base |
| Caméra déplacée | Comparaison de l'image à une image de référence (points d'intérêt) ; luminosité et netteté | Décalage de plus de 2 % de la largeur | Les zones, dessinées en pixels, ne tombent plus sur les pistes : **tout le comptage est faux** | ❌ à ajouter |
| Saison | Date | Changement de saison | Le modèle et les seuils ont été réglés sur la neige, de décembre à mars | Connu d'avance : recompter un échantillon à l'ouverture d'été |
| **Erreur mesurée** | S1 à S5 (`docs/evaluation.md`) et statut des zones (`python -m flowview.study status`) sur l'échantillon recompté | Un seuil S1 à S5 non tenu, ou une zone qui change de statut | **Le seul déclencheur d'un ré-entraînement** | ✅ outils prêts ; échantillon à organiser |

**Suivi dans MLflow :** une expérience « dérive » par caméra, un run par nuit, avec les signaux en métriques. C'est l'option 3 de l'énoncé (« calcul réel des indicateurs de dérive… dans MLflow, avec alerte ») : elle n'est pas construite.

**Ce qu'on sait déjà de nos points faibles**, donc ce qu'il faut regarder en premier (fiches 0042 à 0045) :
- **A2 et A3 sont en tendance :** YOLO26s y sous-compte de 27 % et 18 %.
- **Les personnes de moins de 10 px :** YOLO26s n'en retrouve que 29 %.
- **Les petites scènes (S2) :** à surveiller, car un sapin pris pour une personne y pèse lourd.

## 5. Ré-entraîner, et remplacer un modèle sans casse *(proposé par l'agent)*

**Ce qui déclenche** (veille Q6) :
1. **Une erreur mesurée** qui dépasse un seuil S1 à S5 sur une caméra ou une condition (brouillard, nuit, été).
2. **Une nouvelle caméra ou une nouvelle station** : nouveau domaine, donc un lot annoté et un réglage des seuils.
3. **Jamais un signal indirect seul :** il déclenche un recomptage, pas un entraînement.

**Le circuit**, déjà rodé à la main lors du passage de YOLO26n à YOLO26s (fiche 0045) :

| Étape | Outil | Critère pour passer à la suite |
|---|---|---|
| 1. Annoter les images qui posent problème, plus des exemples négatifs (sapins, poteaux, sièges vides) | CVAT, pré-annotation par le modèle (`flowview/preannotate.py`) | Lot vérifié par un humain |
| 2. Fine-tuning léger d'un modèle pré-entraîné | Ultralytics, laptop ou Colab ; un run MLflow par essai | Run complet : données, paramètres, poids |
| 3. Régler les seuils par caméra sur une moitié, juger sur l'autre | `flowview.evaluate`, `flowview.compare` (même règle que la fiche 0041) | Aucun seuil S1 à S5 moins bon sur le **jeu de référence figé** (non-régression), et mieux sur les images qui ont posé problème |
| 4. Remesurer le statut des zones | `python -m flowview.study status` | Statuts relus par un humain |
| 5. Essai en ombre | Le nouveau modèle tourne à côté de l'ancien pendant 7 jours, sans être affiché | Écart des comptes expliqué, image par image |
| 6. Validation et déploiement | Le modèle validé est promu dans le registre MLflow, puis livré dans une nouvelle image Docker, une station à la fois | Validation humaine (Romuald, puis l'exploitant) |
| 7. Retour arrière | Remettre l'ancienne image Docker (poids et `configs/detector.json` vont ensemble) | Une commande, testée à chaque version |

**La CI garde la porte ✅ en partie :** les tests de comptage, de règles et de routes tournent à chaque PR vers `dev`. Le test de non-régression sur le jeu de référence n'y est pas : les images ne sont pas dans Git (fiche 0021). Il tourne en local, avec `python -m flowview.compare`.

## 6. Ce qui reste à décider ou à construire

| Sujet | Statut |
|---|---|
| Architecture edge et centre (§ 2) | ✅ Validée par Romuald le 2026-12-16 |
| Séparer `web` et `worker`, route `/healthz` (§ 3, étapes 1 et 2) | À construire avant une vraie mise en production |
| Confiances gardées par mesure, bouton de signalement, détection de caméra déplacée (§ 4) | À construire ; c'est le minimum pour un vrai suivi de dérive |
| Mode direct sur une vraie vidéo de station | Construit et vérifié sur un panoramique d'image réelle (fiche 0049) ; la marche réelle, les croisements et les groupes restent à vérifier avec une vidéo autorisée |
| Test de charge (option 2 de l'énoncé : « combien d'analyses simultanées avant dégradation ? ») | Non fait. La mesure par cycle (`notes_cpu.md`) en donne l'ordre de grandeur pour l'inférence ; le front n'est pas mesuré |

## Sources
- Énoncé, `sujet/Place_Publique_V2.docx`, partie « Architecture de production » et options ; `docs/sujet-recap.md`.
- Veille Q4 (architectures), Q5 (MLOps) et Q6 (dérive), avec leurs sources : Flask *Deploying to Production*, SQLite *WAL*, Sculley et al. 2015, Google Cloud *MLOps*, Gama et al. 2014, Rabanser et al. 2019.
- Mesures : `notes_cpu.md`, `notebooks/03_comparaison_modeles.ipynb`, fiches 0041 à 0046.
- Code : `app/`, `flowview/`, `.github/workflows/`, `docker-compose.yml`. Mode direct : fiche 0049.
