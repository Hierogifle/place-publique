# 0049 — Suivi des personnes sur vidéo : un numéro par personne le temps qu'elle est dans le champ, des passages comptés, seuls les chiffres gardés

- **Date :** 2026-12-16
- **Statut :** Acceptée (le besoin vient de Romuald) ; conception proposée par l'agent
- **Décideurs :** Romuald
- **Complète :** [0046](0046-images-de-la-journee-sans-flou.md) (images de la journée), [0047](0047-architecture-de-production.md) (un boîtier par station)

## Contexte
Le service mesure une image fixe toutes les 5 minutes. Le mode direct prévu par la veille (Q4) n'existait pas dans le dépôt : aucune vidéo n'était analysée, et aucune personne n'était suivie d'une image à l'autre.

## Décision de Romuald
- Le besoin : « le traçage et l'identification des personnes sur les vidéos », puis « tu fais en sorte d'y trouver… fais-le! ».

## Proposé par l'agent (appliqué)
- **Suivre, pas identifier.** Chaque personne détectée reçoit un numéro tant qu'elle reste dans le champ. Le numéro vit en mémoire et disparaît avec elle. Il n'y a ni visage, ni apparence gardée, ni reconnaissance d'une personne qui revient. Le mot « identification » n'est donc pas employé.
- **Le suivi, `flowview/track.py`** (écrit pour le projet, sans nouvelle dépendance ; la bibliothèque de suivi d'Ultralytics aurait installé un paquet tout seul) :
  1. il prédit où chaque personne sera, à partir de sa vitesse ;
  2. il associe d'abord les détections sûres (confiance ≥ 0,4) par recouvrement des boîtes ;
  3. puis les détections faibles (0,15 à 0,4), seulement pour prolonger une personne déjà suivie ; elles ne créent jamais de nouvelle personne ;
  4. puis, pour les petits skieurs, par distance entre centres, en hauteurs de personne. Ce dernier étage vient d'une mesure : sans lui, des boîtes de 14 px qui avancent de 8 px ne se recouvrent plus, et le suivi donnait 107 numéros pour 29 personnes ;
  5. une personne non revue pendant une seconde de vidéo est oubliée.
- **Images sautées :** quand le modèle est plus lent que la vidéo, on saute des images pour rester à l'heure. Le suivi sait combien d'images ont passé et élargit la distance permise d'autant.
- **Comptage des passages :** une ligne tracée sur l'image. Une personne compte une fois quand ses pieds la franchissent, dans un sens ou dans l'autre. La page dit le sens en mots (« vers la gauche »).
- **Page « En direct »** (`/live`, lien en haut du tableau de bord) :
  - la vidéo analysée : boîtes, trajectoires des pieds, ligne de comptage ;
  - les personnes dans l'image et les passages dans chaque sens, mis à jour chaque seconde ;
  - un tableau minute par minute.
- **Source :** `FLOWVIEW_VIDEO`, un fichier rejoué en boucle ou l'adresse d'un flux autorisé par la station ; `FLOWVIEW_LINE` place la ligne. La source se règle au lancement, jamais par un formulaire web. Le direct a son propre modèle, pour ne pas retarder les mesures des caméras.
- **Ce qui est gardé :** une ligne par minute (`live_minutes`) : passages dans chaque sens, personnes au plus et en moyenne. Aucune image de la vidéo n'est écrite, aucun numéro de suivi n'est gardé.
- **Dépendances :** le suivi demande scipy (association) et OpenCV (lecture de la vidéo). scipy est ajouté à l'image Docker et à `requirements-ml.txt`, car Ultralytics ne l'installe pas. Le service ne les charge que si une source vidéo est réglée : sans elles, il démarre et la page « En direct » explique comment brancher une source. `requirements-dev.txt` donne à la CI numpy, pandas, scipy et OpenCV ; sans lui, les tests de statistiques (fiches 0043 et 0044) et ceux du suivi échoueraient dès que les PR visent `dev`.
- **Au plus 3 spectateurs du flux vidéo en même temps :** chacun occupe un des 8 fils du serveur. Au-delà, l'image est refusée, et les chiffres restent à jour sur la page.

## Options écartées
- **Le suivi intégré d'Ultralytics (ByteTrack) :** il installe un paquet supplémentaire au premier appel, ce qui est refusé dans ce projet.
- **La ré-identification par l'apparence :** elle reconnaîtrait une personne qui revient ; c'est un traitement plus intrusif, inutile pour compter des flux (voir `conformite.md`).
- **Garder les trajectoires :** une trajectoire datée suffit à suivre une personne dans la station ; seuls les totaux par minute sont gardés.

## Vérifié par l'agent
- **Tests (83 au total) :** recouvrement et association, deux personnes qui gardent leur numéro, une occlusion courte, une détection faible qui ne crée personne, un passage hors du segment, des pieds pile sur la ligne, des images sautées, le sens en mots, la page sur une vidéo, la page sans source, les places de spectateurs.
- **Sur de vrais pixels.** Aucune vidéo de station n'est dans le dépôt. La vérification utilise un panoramique de 50 images (8 px par image) sur une image de référence de Grizzly : chaque personne bouge alors d'exactement 8 px, ce qui donne la vérité.

  | Images analysées | Numéros (≈ 27 personnes) | Liens qui suivent le mouvement | Passages (8 attendus) |
  |---|---|---|---|
  | 1 sur 1 | 28 | 99,8 % | 8 |
  | 1 sur 2 | 26 | 98,5 % | 8 |
  | 1 sur 3 | 34 | 91,2 % | 6 |
  | 1 sur 5 | 30 | 87,7 % | 5 |

  Le suivi tient tant que les petits skieurs bougent de moins d'une largeur de boîte entre deux analyses.
- **Le service avec cette vidéo :** environ 4 images analysées par seconde ; 8 passages par boucle, tous dans le même sens ; la minute écrite en base ; la page vérifiée au navigateur.

## Limites
- 🔎 **La marche réelle n'est pas vérifiée.** Le panoramique prouve que le suivi garde chaque personne quand tout bouge ensemble. Il ne montre pas les croisements, les groupes serrés ni les demi-tours. Il faut une vraie vidéo : un téléchargement avec l'accord de Romuald, ou un flux autorisé par la station (fiche 0024).
- **Le débit dépend de la machine :** 4 à 5 images par seconde ici. Sur une caméra à 25 images par seconde, on analyse donc 1 image sur 5 ou 6. Ça suffit si les personnes bougent peu entre deux images, ce qui reste à mesurer sur une vraie vidéo.

## Sources
- `flowview/track.py`, `app/live.py`, `app/templates/live.html`, `app/db.py` (`live_minutes`), `tests/test_track.py`.
- Méthode inspirée de ByteTrack (Zhang et al., 2022) : association en deux temps, détections sûres puis faibles.
