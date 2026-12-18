# Frise chronologique — FlowView · Place Publique

*État au 17/12/2026, 12 h, complété à 15 h 30 (fin de la reprise de l'historique). Construite à partir du journal, des 58 fiches de décision, de l'historique Git (61 commits, PR #1 à #18) et du code. ✅ = vérifié ; 🔎 = supposé ou pas encore mesuré. « Agent » = Claude ; « Romuald » = décision de Romuald.*

## 0. En bref

- **Le sujet :** compter les personnes visibles sur 2 ou 3 webcams publiques, stocker les comptes et les montrer dans une application web avec graphiques et alerte, en trois paliers.
  - **Palier 1 :** un comptage mesuré.
  - **Palier 2 :** un service de bout en bout.
  - **Palier 3 :** tests, Docker, CI, conformité, architecture.
- **Ce qui tourne aujourd'hui :**
  - un service sur les 10 caméras des Arcs : 7 webcams photo et 3 livecams vidéo sur YouTube, avec YOLO26s ;
  - un accueil en maquette 3D, avec le pilotage de la journée en dessous.
- **Ce qui est mesuré ✅ :** les 5 seuils S1 à S5 passent sur 3 webcams (Arcabulle, Grizzly, Mont-Blanc). La mesure porte sur la moitié test des images de référence, que le réglage n'a jamais vue.
- **Ce qui n'est pas mesuré 🔎 :**
  - la précision sur les 4 autres webcams photo ;
  - les livecams de jour ;
  - les passages comptés en direct.
- **Git :**
  - `main` ne contient que le premier commit ;
  - `dev` a les PR #1 à #12 ;
  - les PR #13 à #18 sont ouvertes et empilées ;
  - le travail des fiches 0050 à 0058 est sur la branche `feat/palier-3-normale-direct`, et celui des fiches 0057 et 0058 n'est pas commité.

## 1. Ce qui a été utilisé, et pourquoi

| Outil | Rôle | Pourquoi celui-là |
|---|---|---|
| Python, pytest, ruff | Tout le code, 110 tests, contrôle du style | Langage imposé par le sujet ; tests exigés au palier 3 |
| Git, GitHub, GitHub Actions, ghcr.io | Branches, PR, CI (ruff, pytest, build Docker), CD (image publiée) | Exigé au palier 3 ; l'historique Git compte dans la note individuelle |
| Archive officielle des webcams (lecteur webcam-hd) | Images du jeu de référence (18 543 × 3 953 px) et images du service | Seule source d'images de **notre** contexte avant l'ouverture du 12/12 (fiches 0022 et 0024) |
| CVAT (local, Docker) | Annotation par points et dessin des zones | Gratuit, local (les images ne sortent pas), API pour pré-remplir |
| Ultralytics YOLO26 (n, s, m, x), RT-DETR-l | Détection des personnes, classe COCO `person` | Pré-entraîné COCO, sans entraînement de zéro (exigé) ; YOLO26x pour la pré-annotation, YOLO26s en service (fiche 0045) |
| Découpage en tuiles maison | Tuiles de 640 px agrandies deux fois, fusion des doublons | Sur un panorama de 18 000 px, les skieurs font 10 à 30 px : sans tuiles, le modèle n'en voit presque aucun |
| pandas, scipy, MLflow | Statistiques (bootstrap, Wilcoxon, appariement hongrois), comparaison des modèles | Exigé : MLflow dès qu'on compare des modèles (fiches 0043 et 0044) |
| Flask, waitress, Jinja | Application web | Imposé par le sujet ; waitress parce que gunicorn ne tourne pas sous Windows |
| APScheduler | Une mesure par caméra toutes les 5 min, 3 essais | Proposé par le sujet |
| SQLite (mode WAL, une connexion par fil) | Mesures horodatées en UTC, cadres, minutes du direct | Imposé ; une connexion par fil après des pertes de mesures (journal du 16/12) |
| Docker, docker compose | Service en conteneur, démo en une commande | Exigé au palier 3 (fiche 0040) |
| yt-dlp, OpenCV | Lecture des livecams YouTube en 1080p | Les 3 livecams des Arcs ne sont diffusées que sur YouTube (fiche 0054, accord de Romuald) |
| Suivi maison (`flowview/track.py`) | Un numéro par personne, passages | Le suivi d'Ultralytics (ByteTrack) installe un paquet tout seul, ce qui est refusé (fiche 0049) |
| three.js, tuiles de relief Terrarium, OpenStreetMap | Maquette 3D des Arcs : relief, remontées, pistes | Choix de Romuald, sur ses références de CRM 3D (fiches 0015 et 0055) |
| Graphique de la journée maison (SVG) | Courbe de 8 h à 20 h : attendu, plage normale, mesuré, jalons | Remplace Chart.js : l'axe devait être fixe et lisible (fiche 0058) |
| Données de l'Éducation nationale et des pays voisins | Vacances scolaires (France A, B, C, Belgique, Pays-Bas, Angleterre) | Une journée de vacances ne se compare pas à une journée de semaine (fiche 0048) |
| Skills de direction artistique (designskills, design-taste) | Stratégie de marque, maquettes, logo | Fiche 0007 |

## 2. La frise, jour par jour

### Mardi 17/11 — Lancement, cadrage et marque (fiches 0001 à 0020)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Sujet rangé dans `sujet/`, guide du formateur hors du dépôt (0001) | Le dépôt est public | ✅ |
| Client de démo : Les Arcs, Brides-les-Bains en plan B (0003) | Grande station, webcams publiques ; ouverture le 12/12 | Risque n°1 : pas de foule avant le 12/12 |
| Marque FlowView ; « Place Publique » reste le nom du projet (0004) ; photos libres, pas d'IA (0005) ; concurrents Wintics, Viziosense, Safari AI (0006) | Se présenter comme un produit devant un panel « clients et investisseurs » | |
| Stratégie de marque : serein, respecté dans son métier, en confiance ; ennemi : l'écran ; muses ; socle fixe (0008 à 0013) | Une émotion décidée avant tout choix visuel | `.agents/brand.md`, `.agents/brand-strategy.md` |
| Direction artistique : piste 04 « Les Crêtes, vues du refuge » (0014) | Choisie par Romuald entre 3 pistes | `.agents/design.md` validé |
| **Écran principal = maquette 3D sur le patron « CRM 3D » (0015)** : maquette au centre, pastilles, 4 chiffres clés, panneau de détail, frise du jour, **colonnes de suivi** en bas | Références d'interface de Romuald (garage, immobilier, bâtiment) | `.agents/stylescapes/maquette.html`, `design.md` § 9 |
| Git : `main` et `dev` protégées, CI et CD (0017) ; chacun sa branche puis branches de feature (0028, corrige une proposition de l'agent notée à tort comme décision) | Exigé ; historique individuel noté | PR #1 à #3 |
| Pas de répartition des tâches : Romuald porte l'essentiel (0018) | Décision de Romuald | |
| Veille v1, questions Q1 à Q8 | Exigée | `veille.md` |
| Socle périodique d'abord, puis mode direct avec suivi (0019) | Romuald veut le plus ambitieux, par étapes mesurées | |
| Logo « le refuge éclairé » (0020) | Choisi entre 8 esquisses | `.agents/assets/logo/` |

### Mercredi 18/11 — Palier 1 : sources, droits, jeu de référence, seuils (fiches 0021 à 0027)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Sources : les webcams sont des panoramas JPG, avec une **archive quotidienne depuis le 01/10/2025** | Il faut des images de foule avant l'ouverture | `docs/sources.md` |
| Droits : usage pédagogique sans autorisation, avec garde-fous (0021) | Décision de Romuald ; les mentions légales interdisent la reproduction | Rien dans Git, peu d'images |
| Jeu de référence tiré de l'archive 2025-2026 d'Arcabulle, Grizzly et Mont-Blanc (0022, remplace 0016) | Le seul moyen d'avoir des images de **notre** contexte | |
| Tirage au sort par strates, graine fixe, avant de voir les images (0023) ; 3 × 80 images, plus un contrôle de 3 × 10 (0025) | Éviter de choisir des images faciles | 270 images collectées, empreintes SHA-256, jeu figé ✅ |
| Collecte scriptée, limitée aux images que le lecteur officiel charge lui-même, une requête toutes les 5 s (0024) | Rester dans un usage raisonnable de l'archive | Images en 18 543 × 3 953 px |
| CVAT installé en local | Annoter sans sortir les images | |
| **Seuil d'acceptabilité S1 à S5, écrit avant tout modèle (0026)** | Exigé : un seuil justifié par l'usage, fixé avant les résultats | S1 ≤ 20 %, S2 ≤ 1,5, S3 ±10 %, S4 ≤ 25 %, S5 ≤ 0,5 |
| 8 classes et un seuil par classe (0027) | Première intention | Fusionnées plus tard (0031) |

### Jeudi 19/11 — Zones et séance A (fiches 0028 et 0029)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Zones de comptage dessinées par Romuald dans CVAT ; séance A par points (0028) | Compter là où l'exploitant décide quelque chose, pas dans le ciel | |
| Séance A : 24 images comptées par Romuald sans aide ; module de pré-annotation prêt (0029) | Mesurer le biais d'ancrage d'une pré-annotation | |

*Aucun commit du 20/11 au 2/12 : période en entreprise 🔎 (dates exactes jamais notées dans le plan).*

### Jeudi 3/12 — Zones par piste, une seule classe, zones v3 (fiches 0030 à 0034)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Zones v2 : 33 zones par piste (0030) | Le modèle trouvait des skieurs lointains oubliés à la main | |
| Skieur, snowboardeur et piéton fusionnés en `personne` (0031) | Décision de Romuald, faute de temps | S6 supprimé |
| Point au milieu du corps, zone décidée aux pieds (0032) | 50 points sur 52 étaient des doublons posés sur les skis | |
| Séance A corrigée par l'agent, à la demande de Romuald (0033) | Gagner du temps | 469 ajouts, 29 suppressions |
| **Zones v3 : une zone = une décision de l'exploitant**, 4 + 3 + 2 zones (0034) | Zones v2 trop petites et trop lointaines | `configs/zones_lesarcs.json` v3 |

### Lundi 14/12 — Séance B, baseline, service du palier 2 (fiches 0035 à 0039)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Séance B : 216 images pré-annotées par YOLO26x, corrigées par l'agent (0036) ; Romuald contrôle 10 images tirées au sort (0035, 0037) | Vérité terrain exigée ; contrôle humain de la correction | 15 664 points ; 17 731 personnes au total |
| Baseline, notebook 01 (étapes 1.5 à 1.7) | Exigée | Image entière : −96 % ❌ ; tuiles de 1 280 px : 3 seuils sur 5. **Cause : la taille des personnes** (rappel de 11 % sous 10 px) |
| Morceaux de zones grisés par erreur (0039) | Défaut trouvé en mesurant | Comparaison sur les seules parties annotées |
| **Service du palier 2 (0038)** : API, SQLite, planification, front, alerte à 1,5 × la normale et + 5 personnes, rejeu | Exigé | Une caméra ajoutée depuis l'interface ✅ |

### Mardi 15/12 — Docker, étape 1.8, statistiques, choix du modèle (fiches 0040 à 0045)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Service en conteneur et démo en une commande (0040) | Exigé au palier 3 | PR #12 fusionnée |
| **Étape 1.8 (0041)** : tuiles de 640 px agrandies deux fois ; seuil de confiance par caméra réglé sur une moitié, jugé sur l'autre ; S5 redéfini par Romuald | Rendre visibles les skieurs lointains ; écarter les petits sapins de Grizzly | **5 seuils sur 5** sur la moitié test ✅ |
| Cartes de qualité et de passage (essais) | Idée de Romuald : où le modèle est fiable | Point noir sous le télésiège d'Arcabulle |
| Zones v4 proposées par l'agent, **rejetées** par Romuald ; zones v3.1 : marge d'une personne et statut mesuré par zone (0042) | « Les zones v3 à la main étaient beaucoup mieux » | G3 retirée, A2 en tendance ; Grizzly à 0,25 |
| Notebook 02 : bootstrap, Wilcoxon, appariement hongrois (0043) | Prouver que les gains ne sont pas du hasard | Gain de l'étape 1.8 : p = 4·10⁻⁵ |
| **Notebook 03 : 7 configurations comparées, MLflow, `notes_cpu.md` (0044)** | Exigé ; demandé par le professeur | YOLO26m compte le mieux mais 377 s sur processeur ; RT-DETR-l compte moins bien |
| **Le service passe à YOLO26s (0045)** | Décision de Romuald | S1 6,2 %, S2 0,67, S3 −1,2 %, S4 5,2 %, S5 0,26 ✅ ; 142 s par cycle sur processeur |

### Mercredi 16/12 — Conformité, architecture, mise en service réelle (fiches 0046 à 0055)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| `conformite.md` ; images gardées 24 h, **sans flou** (0046) | Romuald : la station est responsable des images, FlowView les traite pour elle | RGPD, AIPD simplifiée, AI Act, licences |
| `architecture.md` : un boîtier par station, un centre commun (0047) | Exigé ; edge validé par Romuald | Dérive et ré-entraînement sur le papier |
| Normale par type de jour (semaine, repos, vacances), lissée sur ±30 min, fourchette « 8 jours sur 10 » (0048) | Demande de Romuald, vacances comprises | Remplacée le 17/12 par ±2 écarts types (0058) |
| Mode direct : suivi des personnes, passages sur une ligne (0049) | Extension voulue par Romuald | 99,8 % de liens justes sur un panoramique ; pas vérifié sur une vraie foule |
| README final ; support de soutenance v1 **rejeté** (« slop IA »), v2 en 33 diapositives (0050) | La soutenance | v2 à relire par Romuald |
| **Service lancé sur les vraies webcams** à 14 h 57 | « Montre-moi que ça fonctionne en temps réel » | ✅ |
| Arcabulle lu en pleine résolution (0051) | Mesuré : à 600 px, −71 % | 176 personnes au lieu de 49 sur la même scène |
| Une connexion SQLite par fil | Des mesures se perdaient | Test de 8 fils ✅ |
| Image mal assemblée = « pas de donnée » (0052) | Mont-Blanc montrait deux panoramas superposés | 0 image propre rejetée sur 299 |
| Une photo comptée une fois (0053) | Romuald : compter quand une nouvelle image arrive | Grizzly : 6 photos pour 36 mesures avant |
| **Livecams Vagère et Arc 2000 sur YouTube** (0054) | L'agent avait dit à tort qu'il n'y avait pas de vidéo | ≈ 10 analyses/s par livecam |
| **Accueil = maquette 3D sur les vraies mesures** (0055) | Le CRM de la fiche 0015 | Pastilles, alertes au-dessus et en dessous, image zoomable |

### Jeudi 17/12 — Livecams, interface refaite, pilotage (fiches 0056 à 0058)

| Ce qui a été fait | Pourquoi | Résultat |
|---|---|---|
| Livecams qui tournent : un chiffre par vue, jamais additionné (0056) | « Il ne faut pas faire 6 plus 6 » | Vues apprises **de nuit** seulement |
| **Interface refaite (0057)** : les 10 caméras (7 webcams, 3 livecams ; Mont-Blanc retiré, figé depuis le 20/11), un écran de choix, direct à 30 images/s | Retour de Romuald : « c'est de la merde » (clics morts, 3 webcams sur 7, direct à 0,5 image/s) | ✅ ; **mais l'agent a retiré le pilotage sous la 3D sans qu'on le lui demande** |
| **Pilotage rétabli et refait (0058)** : station de 8 h à 20 h, « À regarder maintenant », tableau caméra par caméra | Demande de Romuald | ✅ vérifié au navigateur |
| Attendu ± 2 écarts types ; alertes « trop de monde » et « trop peu » (0058) | Décision de Romuald | Affiché depuis la fin de la reprise : 3 jours de semaine comparables (14 au 16/12) ✅ |
| Jalons des horaires des remontées, lus sur lesarcs.com (0058) | Demande de Romuald | `configs/opening_hours_lesarcs.json` |
| Cadres fins colorés par certitude ; cadres du direct posés sur l'image analysée (0058) | Cadres épais, décalés, traits orange inutiles | 19 à 20 analyses/s page ouverte ✅ |
| Règle plus stricte pour les caméras sans réglage (0058) | Arpette comptait des rochers | Précision 74 → 83 %, rappel 82 → 71 % (sur les 3 caméras de référence) |
| **Reprise de l'historique depuis l'archive**, de 10 h 59 à 13 h 56, avec l'accord de Romuald | Donner aux 7 webcams les jours passés (12 au 16/12) | 895 images, 882 comptées ✅. À 14 h 30, Varet en « trop de monde » (22 au lieu de 6) et Arpette en « trop peu » (47 au lieu de 86) : vraies personnes, vérifiées à l'œil ✅ |
| Faux « image mal assemblée » sur Arpette (fiche 0052) | 10 images propres sur 99 écartées : son panorama à 360° se répète à 66 % de la hauteur | Copie cherchée entre 15 et 55 % de la hauteur ; les vrais dédoublements (34 et 36 %) restent écartés ✅ |
| Graphique et chiffres du pilotage corrigés (0058) | Vu en se mettant à la place de l'exploitant : axe jusqu'à 1 000 pour des courbes à 450 ; « attendu 314 » à côté de « pic attendu 313 » | Axe ajusté (600) ; pic de la journée, marqué « déjà passé » s'il l'est ✅ |

## 3. Ce qui a été essayé puis abandonné

| Essai | Remplacé par | Pourquoi |
|---|---|---|
| Données en trois temps (jeux publics, autre station, Les Arcs) | Archive des Arcs (0022) | L'archive donne déjà des foules de la saison passée |
| 8 classes | Une classe `personne` (0031) | Temps d'annotation |
| Zones v2 (33 zones), zones v4 (calculées) | Zones v3 à la main, puis v3.1 (0034, 0042) | Zones v2 trop lointaines ; v4 refusées par Romuald |
| Comptage à l'aveugle de 10 images | Contrôle des points de l'agent (0037) | Choix de Romuald |
| Image entière, puis tuiles de 1 280 px | Tuiles de 640 px agrandies deux fois (0041) | −96 %, puis −16 % de biais |
| YOLO26n | YOLO26s (0045) | Compte mieux et tient sur processeur |
| Flou des personnes | Sans flou, images gardées 24 h (0046) | Décision de Romuald |
| Alerte à 1,5 × la normale ; fourchette « 8 jours sur 10 » | ± 2 écarts types (0058) | Décision de Romuald |
| Image publique de 600 px | Pleine résolution du lecteur (0051, puis les 7 webcams en 0057) | −71 % à Arcabulle |
| Support de soutenance v1 | v2 scientifique (0050) | « Slop IA » |
| Graphique Chart.js sur 24 h glissantes | Graphique de la journée, de 8 h à 20 h (0058) | Commençait la veille, heures à la seconde |

## 4. Ce qui reste à faire

### Priorité 1 · La note et la soutenance
1. **Date de soutenance à confirmer 🔎.** Le journal et le plan disent le 15/12/2026, mais le travail continue le 17/12.
2. **Fusionner les PR #13 à #18 dans l'ordre vers `dev`, puis `dev` vers `main`.** `main` ne contient que le premier commit. La CI ne tourne qu'une fois les PR reciblées.
3. **Commiter le travail des fiches 0057 et 0058.**
4. **Veille :** chaque membre signe au moins 2 questions. La colonne « Auteur » de `veille.md` est toujours vide.
5. **Mettre à jour les documents restés sur l'état du 16/12** : README, `point-avancement.md` (« 3 webcams », « maquette 3D pas commencée », alerte à 1,5 ×), `conformite.md`, `architecture.md`, support de soutenance.
6. **Faire valider par Romuald** ce qui est encore « proposé par l'agent » : fiches 0050, 0051, seuil de 0052, et les règles de 0058 proposées par l'agent.
7. **Répéter la démo.**

### Priorité 2 · La fiabilité du produit
1. ~~Finir la reprise de l'historique~~ : fait le 17/12 ✅. **Reste :** l'écart type ne repose que sur 3 jours de semaine, d'où des alertes fréquentes (Varet : 6 ± 3). Il se stabilisera avec les jours.
1. **Vanoise Express** : sa webcam filme la vallée de loin, personne n'y est visible (0 sur 115 images). À décider par Romuald : la garder en paysage, sans comptage, ou autre chose.
2. **Mesurer la précision sur les 4 nouvelles webcams photo** (Varet, Arpette, Aiguille Rouge, SnowPark) et le Vanoise Express : aucune vérité terrain n'existe pour elles.
3. **Réapprendre les vues des livecams de jour** (enregistrements faits le 17/12, pas encore exploités).
4. **Valider le direct sur une vraie foule** : passages, croisements, groupes.
5. **Régler les paramètres jamais mesurés** : chevauchement des tuiles, fusion des doublons, augmentation au test, réglages du direct.
6. **Relire les horaires des remontées** pendant la saison (vacances, printemps).

### Priorité 3 · Les extensions
1. **Fine-tuning ciblé** (sapins en négatifs, skieurs lointains), sur un jeu séparé du jeu de référence, comparé dans MLflow.
2. **gunicorn et test de charge.**
3. **Indicateurs de dérive suivis dans MLflow.**
4. **README en anglais et vidéo de démo.**

## 5. Incohérences relevées en faisant cette frise
- **Date de soutenance :** voir la priorité 1.
- **Deux fiches portent le numéro 0028** (zones et points ; branches).
- **La FAQ de `point-avancement.md`** disait que le chevauchement des tuiles et la fusion des doublons avaient été réglés. C'était faux ; c'est corrigé le 17/12.
