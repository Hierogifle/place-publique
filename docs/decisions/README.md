# Journal des décisions — FlowView · Place Publique

Chaque choix structurant du projet est consigné ici **au moment où il est pris** : ce qu'on a décidé, pourquoi, ce qu'on a écarté et à quel prix. Objectif : ne perdre aucune justification d'ici la soutenance du 15 décembre 2026, et pouvoir répondre à « pourquoi ça et pas autre chose ? » sur n'importe quel module.

## Règles
- **Une décision = un fichier** `NNNN-titre-court.md`, numéroté dans l'ordre, jamais renuméroté.
- **On ne réécrit pas l'histoire** : si une décision change, on crée une nouvelle fiche qui *remplace* l'ancienne, et on passe l'ancienne au statut `Remplacée par NNNN`.
- **On distingue** ce qui a été **vérifié** (✅, avec la source) de ce qui est **supposé** (🔎).
- Les points d'étape (ce qui a été fait, quand) vont dans [journal.md](../journal.md) ; les fiches ici ne gardent que les *choix*.

## Index

| N° | Date | Décision | Statut |
|---|---|---|---|
| [0001](0001-sujet-et-guide-formateur.md) | 2026-11-17 | Sujet rangé dans `sujet/`, guide formateur gardé hors du dépôt public | Acceptée |
| [0002](0002-branches-personnelles.md) | 2026-11-17 | Branches `Romuald` et `Olivier` créées | Rétablie par 0028 |
| [0003](0003-station-les-arcs.md) | 2026-11-17 | Client de démonstration : Les Arcs plutôt que Brides-les-Bains | Acceptée |
| [0004](0004-nom-de-marque-flowview.md) | 2026-11-17 | La marque est FlowView ; « Place Publique » = nom du projet | Acceptée |
| [0005](0005-imagerie-unsplash-pexels.md) | 2026-11-17 | Images : photo libre Unsplash/Pexels, pas de générateur IA | Acceptée |
| [0006](0006-panel-concurrentiel.md) | 2026-11-17 | Panel de concurrents retenu pour la DA | Acceptée |
| [0007](0007-outillage-direction-artistique.md) | 2026-11-17 | Outillage DA : skills designskills + design-taste | Acceptée |
| [0008](0008-emotion-serein-ennemi-ecran.md) | 2026-11-17 | Émotion n°1 « serein » ; ennemi principal : l'écran | Acceptée |
| [0009](0009-trois-serenites-de-la-journee.md) | 2026-11-17 | Trois sérénités selon le moment : refuge (matin), guide (journée), pilote (incident) | Acceptée |
| [0010](0010-empiler-les-trois-serenites.md) | 2026-11-17 | Les trois sérénités sont empilées : refuge = matière, guide = données, pilote = alerte | Acceptée |
| [0011](0011-trio-emotionnel.md) | 2026-11-17 | Trio d'émotions : serein, respecté dans son métier, en confiance | Acceptée |
| [0012](0012-muses-retenues.md) | 2026-11-17 | Muses retenues : bois vécu, tour, guetteur, crêtes, matin, mains, porter, lumière, berceuse | Acceptée |
| [0013](0013-socle-fixe-et-marge.md) | 2026-11-17 | Socle fixe (patine, silence, une alerte, chiffre honnête, voix du sage) et marge de liberté | Acceptée |
| [0014](0014-direction-artistique-piste-04.md) | 2026-11-17 | Direction artistique : piste 04 v2 « Les Crêtes, vues du refuge » | Acceptée (design.md validé) |
| [0015](0015-maquette-3d-et-ecran-crm.md) | 2026-11-17 | La station devient une maquette 3D ; écran sur le patron « CRM 3D » | Acceptée |
| [0016](0016-sources-de-donnees-en-trois-temps.md) | 2026-11-17 | Données en trois temps : jeux d'images, station déjà ouverte, puis Les Arcs | Remplacée par 0022 |
| [0017](0017-workflow-git-et-github.md) | 2026-11-17 | Workflow Git : main et dev protégées, branches de tâche, PR, CI et CD Docker | Acceptée ; branches remplacées par 0028 |
| [0018](0018-pas-de-repartition.md) | 2026-11-17 | Pas de répartition par personne : Romuald porte l'essentiel du projet | Acceptée |
| [0019](0019-socle-periodique-puis-temps-reel.md) | 2026-11-17 | Socle périodique d'abord, mode « direct » avec suivi ensuite | Acceptée |
| [0020](0020-logo-refuge-eclaire.md) | 2026-11-17 | Logo « le refuge éclairé » (montagne et fenêtre unique) | Acceptée |
| [0021](0021-webcams-usage-pedagogique-sans-autorisation.md) | 2026-11-18 | Images des webcams : usage pédagogique sans autorisation, avec garde-fous | Acceptée (garde-fou 2 modifié par 0024) ; garde-fou 4 modifié par 0046 |
| [0022](0022-jeu-de-reference-archive-des-arcs.md) | 2026-11-18 | Jeu de référence tiré de l'archive des Arcs (3 webcams) ; la vidéo vient après | Acceptée |
| [0023](0023-tirage-stratifie-du-jeu-de-reference.md) | 2026-11-18 | Jeu de référence tiré au sort, par strates, avant de voir les images | Acceptée (quotas modifiés par 0025) |
| [0024](0024-collecte-scriptee-adresses-du-lecteur.md) | 2026-11-18 | Collecte scriptée, limitée aux images que le lecteur officiel charge lui-même | Acceptée |
| [0025](0025-pre-annotation-et-taille-du-jeu.md) | 2026-11-18 | 3 × 80 images + contrôle 3 × 10 ; pré-annotation corrigée dans CVAT, biais d'ancrage mesuré | Acceptée |
| [0026](0026-seuil-d-acceptabilite.md) | 2026-11-18 | Seuil d'acceptabilité du comptage (S1 à S5), fixé avant toute mesure | Acceptée (complétée par 0027 ; S5 modifié par 0041) |
| [0027](0027-huit-classes-et-seuils-par-classe.md) | 2026-11-18 | Huit classes comptées (skieur, snowboardeur, piéton, voiture, camion, bus, engin de neige, animal) et un seuil par classe | Acceptée ; personnes fusionnées par 0031 |
| [0028](0028-zones-de-comptage-et-points.md) | 2026-11-19 | On compte dans des zones dessinées par caméra ; la séance A se fait par points | Acceptée ; zones remplacées par 0030 |
| [0029](0029-seance-a-pre-annotee.md) | 2026-11-19 | Séance A pré-annotée par un modèle puis corrigée ; 3 découpes comptées sans aide servent de contrôle | Acceptée |
| [0030](0030-zones-par-piste.md) | 2026-12-03 | Zones de comptage redessinées par piste : 33 zones nommées, la plus petite gagne sur les chevauchements | Acceptée (ordre et image unique proposés par l'agent) |
| [0031](0031-une-seule-classe-personne.md) | 2026-12-03 | Skieur, snowboardeur et piéton fusionnés en `personne` ; S6 supprimé | Acceptée |
| [0032](0032-point-au-milieu-du-corps.md) | 2026-12-03 | Le point se pose au milieu du corps ; la zone se décide aux pieds | Acceptée |
| [0033](0033-correction-de-la-seance-a-par-l-agent.md) | 2026-12-03 | Les 22 images restantes de la séance A sont corrigées par l'agent ; les zones trop lointaines deviennent une limite, zones à redécouper | Acceptée (méthode et seuils proposés par l'agent) |
| [0034](0034-zones-v3-une-zone-une-decision.md) | 2026-12-03 | Zones v3 : une zone = une décision de l'exploitant (4 + 3 + 2 zones) | Acceptée |
| [0035](0035-double-comptage-10-images.md) | 2026-12-14 | 10 images comptées à l'aveugle par Romuald, contre la vérité terrain corrigée par l'agent | Acceptée |
| [0036](0036-correction-de-la-seance-b-par-l-agent.md) | 2026-12-14 | Les 216 images de la séance B sont corrigées par l'agent (2e passe du modèle, pas de balayage visuel complet) | Acceptée (méthode proposée par l'agent) |
| [0037](0037-controle-des-points-au-lieu-du-comptage-a-l-aveugle.md) | 2026-12-14 | Romuald contrôle les points de l'agent sur les 10 images tirées au sort, au lieu de les compter à l'aveugle ; modifie 0035 | Acceptée |
| [0038](0038-service-du-palier-2.md) | 2026-12-14 | Service du palier 2 : Flask + APScheduler + SQLite, YOLO26n par tuiles, alerte à 1,5 × la normale et + 5 personnes | Acceptée (architecture proposée par l'agent) ; flou remplacé par 0046 |
| [0039](0039-zones-en-plusieurs-morceaux-grisees-par-erreur.md) | 2026-12-14 | Des morceaux de zones grisés par erreur à la séance B ; comparaison sur ce qui a été annoté | Acceptée (correctif proposé par l'agent) |
| [0040](0040-docker-et-script-de-demo.md) | 2026-12-15 | Le service en conteneur (CPU, profil `demo`) et la démo en une commande (`scripts/demo.py`) | Acceptée (réglages proposés par l'agent) |
| [0041](0041-tuiles-agrandies-et-seuils-par-camera.md) | 2026-12-15 | Tuiles de 640 px agrandies et seuils par caméra (réglés sur une moitié, jugés sur l'autre) ; S5 mesuré en excès sur le nombre vrai | Acceptée pour S5 ; réglages proposés par l'agent (Grizzly modifié par 0042) |
| [0042](0042-zones-v3-marge-et-statut-mesure.md) | 2026-12-15 | Zones v3 gardées, marge d'une personne, statut mesuré par zone (A2 en tendance, G3 retirée) ; seuil de Grizzly à 0,25 | Acceptée ; règles proposées par l'agent |
| [0043](0043-statistiques-du-comptage.md) | 2026-12-15 | Statistiques du comptage : intervalles par bootstrap, tests de rangs, appariement hongrois (notebook 02) | Acceptée ; méthode proposée par l'agent |
| [0044](0044-comparaison-des-modeles.md) | 2026-12-15 | Comparaison des modèles (YOLO26n/s/m, RT-DETR-l) : même protocole, mAP, coût sur processeur, MLflow ; notes_cpu.md | Acceptée ; modèle du service choisi dans 0045 |
| [0045](0045-service-sur-yolo26s.md) | 2026-12-15 | Le service passe à YOLO26s : seuils réglés par caméra, statut des zones remesuré (A3 passe en tendance) | Acceptée (décision de Romuald) |
| [0046](0046-images-de-la-journee-sans-flou.md) | 2026-12-15 | Images analysées gardées 24 h, sans flou : la station est responsable du traitement, FlowView son sous-traitant ; `conformite.md` | Acceptée (décisions de Romuald) |
| [0047](0047-architecture-de-production.md) | 2026-12-16 | `architecture.md` : un boîtier par station, un centre commun ; la dérive déclenche un recomptage, seule une erreur mesurée déclenche un ré-entraînement | Acceptée (edge validé par Romuald ; le reste proposé par l'agent) |
| [0048](0048-normale-par-type-de-jour.md) | 2026-12-16 | La normale compare un jour aux jours du même type (semaine, week-end et fériés, vacances scolaires en France, Belgique, Pays-Bas, Angleterre), lissée sur ±30 min, avec une fourchette « 8 jours sur 10 » | Acceptée (besoin de Romuald ; règles proposées par l'agent) |
| [0049](0049-suivi-des-personnes-sur-video.md) | 2026-12-16 | Mode direct : chaque personne suivie le temps qu'elle est dans le champ, passages comptés sur une ligne, seuls les totaux par minute gardés | Acceptée (besoin de Romuald ; conception proposée par l'agent) |
| [0050](0050-support-de-soutenance.md) | 2026-12-16 | Support de soutenance : 15 diapositives calées sur les 10 minutes de l'énoncé, aux couleurs de FlowView, chiffres mesurés seulement, sans image de webcam, notes d'orateur | Proposée par l'agent, à valider |
| [0051](0051-source-pleine-resolution-du-lecteur.md) | 2026-12-16 | En direct, Arcabulle se mesure sur l'image pleine résolution du lecteur officiel (−71 % de biais à 600 px) ; Grizzly et Mont-Blanc restent à 600 px, mesurés suffisants | Appliquée par l'agent, à valider |
| [0052](0052-image-mal-assemblee-pas-de-donnee.md) | 2026-12-16 | Une image mal assemblée (scène en double) donne « pas de donnée » : 0 image propre rejetée sur 299, les 2 réelles détectées, seuil 0,12 | Appliquée (accord de Romuald), seuil à valider |
| [0053](0053-une-photo-comptee-une-fois.md) | 2026-12-16 | Une photo n'est comptée qu'une fois, quand la webcam en publie une nouvelle (empreinte SHA-256 du fichier) | Acceptée |
| [0054](0054-livecams-youtube-en-direct.md) | 2026-12-16 | Livecams Vagère et Arc 2000 branchées en direct, lues sur YouTube avec yt-dlp ; passages comptés seulement quand la caméra est immobile | Acceptée |
| [0055](0055-accueil-station-3d-sur-donnees-reelles.md) | 2026-12-16 | L'accueil devient la station en 3D sur les vraies mesures : alertes au-dessus et en dessous de la normale, journée prévue, image zoomable avec ses cadres et ses zones | Acceptée |
| [0056](0056-livecams-qui-tournent-un-chiffre-par-vue.md) | 2026-12-17 | Livecams qui tournent : le suivi suit la caméra ; chaque vue garde le chiffre de son dernier arrêt, jamais additionné ; vues reconnues, nommées et regroupées (village, remontée et pistes) | Acceptée |
| [0057](0057-interface-refaite-toutes-les-cameras-direct-fluide.md) | 2026-12-17 | Interface refaite : les 10 caméras de la station (7 webcams, 3 livecams, Mont-Blanc retiré), un écran pour les choisir, accueil 3D sans fiche imposée, direct fluide à 30 images/s suivi à ~15 analyses/s, bridé à 3/s hors de la page | Acceptée |
| [0058](0058-pilotage-attendu-ecart-type-jalons-cadres-certitude.md) | 2026-12-17 | Pilotage de la journée rétabli sous la 3D (station, alertes, caméra par caméra) ; attendu ± 2 écarts types de 8 h à 20 h, alertes « trop de monde » et « trop peu » ; jalons tirés des horaires des remontées ; cadres fins colorés par certitude ; cadres du direct posés sur l'image analysée ; règle plus stricte pour les caméras sans réglage | Acceptée |
| [0028](0028-chacun-sa-branche-puis-branches-de-feature.md) | 2026-11-18 | Chacun sa branche (`Romuald`, `Olivier`) pendant le développement, branches de feature ensuite ; corrige 0017 | Acceptée |

## Modèle

```markdown
# NNNN — Titre

- **Date :** AAAA-MM-JJ
- **Statut :** Proposée | Acceptée | À revoir | Remplacée par NNNN
- **Décideurs :** Romuald, Olivier

## Contexte
Le problème, les contraintes, ce qu'on savait à ce moment-là.

## Décision
Ce qu'on fait, en une ou deux phrases.

## Options écartées
- Option B — pourquoi non.

## Conséquences
Ce que ça implique, ce que ça coûte, ce qu'il faudra surveiller.

## Sources
```
