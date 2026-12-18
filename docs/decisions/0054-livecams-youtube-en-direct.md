# 0054 — Les livecams Vagère et Arc 2000 branchées en direct, lues sur YouTube

- **Date :** 2026-12-16
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0019](0019-socle-periodique-puis-temps-reel.md) (mode direct, question des conditions YouTube laissée ouverte), [0049](0049-suivi-des-personnes-sur-video.md) (suivi des personnes sur vidéo), [0047](0047-architecture-de-production.md) (flux de la station en production)

## Contexte
La station a 3 livecams vidéo (Vagère, Arc 2000, Varet), en plus des webcams photo. Elles sont diffusées en direct sur YouTube, intégrées au site des Arcs. Le 16/12 à 18 h 15, toutes trois étaient en direct ✅.

Le mode direct (fiche 0049) lit un flux avec OpenCV. Il n'avait jamais été branché sur elles. OpenCV ne lit pas une page YouTube : il faut un outil tiers qui donne l'adresse du flux. Ce serait probablement contraire aux conditions de YouTube 🔎, et la question était restée ouverte depuis la fiche 0019.

## Décision de Romuald
« Branche Vagère et Arc 2000 sur le direct YouTube. On s'en fout, c'est un projet d'école ! » Le projet sera montré dans une vidéo de démonstration sur LinkedIn, sans autre communication, puis archivé une fois fini.

## Application (par l'agent)
- **Lecture :** `yt-dlp` (2026.12.12, ajouté à `requirements.txt`) transforme l'identifiant YouTube en adresse du flux (HLS, 1080p, 30 images/s). OpenCV lit ensuite ce flux.
- **Branchement :**
  - `FLOWVIEW_LIVECAMS` choisit les livecams. Par défaut, le service suit Vagère et Arc 2000. Varet est connue mais n'est pas suivie, parce que son objectif était givré le 16/12.
  - `FLOWVIEW_VIDEO` reste possible pour un fichier ou un flux RTSP.
  - La page « En direct » a un onglet par livecam, avec le lieu et un lien vers la page officielle.
  - Les minutes sont enregistrées sous le nom de la livecam, jamais sous l'adresse du flux.
- **Reconnexion :** l'adresse YouTube ne vaut que quelques heures. Un flux coupé ou figé depuis 15 s est rouvert, après 5 s puis des attentes de plus en plus longues. Les totaux continuent.
- **Le détecteur :** il voit l'image entière, à sa taille réelle (1920 px). Sur une livecam, il ne découpe pas l'image en tuiles comme pour les webcams, car les personnes y sont assez grandes.
  - Mesuré sur la carte graphique : 0,04 s par image entière, contre 0,22 s avec les tuiles.
  - Le détecteur est commun aux deux livecams, mais séparé de celui des webcams photo, qui ne sont donc jamais retardées.
- **Le rythme, mesuré en direct :**
  - Garder seulement l'image la plus récente ne donnait que 1,6 image analysée par seconde : YouTube envoie le flux par blocs de quelques secondes, et le reste du bloc était perdu.
  - Le service garde donc les 4 dernières secondes et les parcourt à son rythme. On passe à environ 10 images analysées par seconde et par livecam ✅.
- **Les caméras tournent :** c'est une découverte du 16/12 au soir.
  - Aucune des deux livecams n'est fixe. Vagère balaie en continu ; Arc 2000 passe par environ 5 vues.
  - Mesuré sur 2 minutes chacune : elles sont immobiles 30 % (Vagère) et 38 % (Arc 2000) du temps, par phases de 6 à 12 s.
  - Pendant un mouvement, tout glisse dans l'image. Une ligne fixe compterait alors des objets immobiles comme des passages.
  - **Garde :** le décalage entre deux images est mesuré par corrélation de phase, sur une copie de 160 px.
    - En dessous de 0,4 px (médiane des 3 dernières images), la caméra est immobile. Les phases immobiles mesurent de 0,0 à 0,3 px, les mouvements 1 px et plus.
    - Le seuil retrouve exactement les 6 et 7 phases immobiles vues à l'œil, et ne bouge pas entre 0,3 et 0,6 px.
  - Pendant un mouvement, les passages sont en pause et la ligne devient grise. Les personnes dans l'image restent comptées.
  - La part de chaque minute où la caméra était immobile est enregistrée (colonne `still_share`) et affichée.
- **Vérifié :**
  - Les deux livecams tournent dans le service, page vérifiée au navigateur.
  - Le 16/12 à 22 h 17 à Arc 2000, 2 piétons ont été détectés au bord gauche de la place. Ce sont de vraies personnes, vérifié sur l'image.
  - Un test fait glisser un panneau, pris pour une personne, à travers la ligne pendant un mouvement de caméra :
    - sans la garde, il compte 1 passage ;
    - avec la garde, il en compte 0.
  - Des tests couvrent aussi la reconnexion, le tampon et les pages par livecam. 96 tests passent.

## Options écartées
- **Demander le flux à la station :** c'est la voie propre pour la production (fiche 0047), mais elle n'est pas immédiate.
- **N'analyser que l'image la plus récente :** mesuré à 1,6 image par seconde, trop peu pour suivre quelqu'un.
- **Une ligne de comptage par vue :** il faudrait reconnaître chacune des vues d'une caméra qui balaie en continu. C'est trop fragile pour le gain attendu.

## Conséquences
- **Conditions de YouTube :** la lecture par un outil tiers est probablement contraire à ces conditions 🔎. Romuald l'assume pour un projet d'école, montré une fois puis archivé.
- **Les passages ne décrivent qu'une partie du temps :** sur une livecam qui tourne, un passage veut dire « quelqu'un a franchi le milieu de la vue montrée, pendant qu'elle était immobile ». Ce n'est pas un flux complet d'un point fixe. La part d'immobilité de chaque minute permet de le lire. Le chiffre fiable en continu, ce sont les personnes dans l'image.
- **Reste à mesurer de jour :** la mesure a été faite la nuit, sur une scène presque vide.
  - La précision du détecteur sur l'image entière n'est pas encore mesurée sur une foule de jour 🔎.
  - La ligne au milieu de la vue n'a pas encore été vérifiée.
- **Coût machine :** deux flux 1080p sont décodés en continu, et la carte graphique est partagée avec les webcams photo.

## Sources
- Livecams des Arcs : <https://www.lesarcs.com/fr/livecams>, vérifiées le 16/12/2026.
- yt-dlp : <https://github.com/yt-dlp/yt-dlp>
- Corrélation de phase, OpenCV `phaseCorrelate` : <https://docs.opencv.org/4.x/d7/df3/group__imgproc__motion.html>
