# 0057 — Interface refaite : toutes les caméras de la station, un écran pour les choisir, un direct fluide et suivi

- **Date :** 2026-12-17
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0055](0055-accueil-station-3d-sur-donnees-reelles.md) (accueil 3D), [0056](0056-livecams-qui-tournent-un-chiffre-par-vue.md) (livecams qui tournent), [0054](0054-livecams-youtube-en-direct.md) (livecams en direct), [0052](0052-image-mal-assemblee-pas-de-donnee.md) (image mal assemblée)

## Contexte
Romuald a testé l'application le 17/12 au matin. Voici ce qu'il a relevé.
- **Accueil :**
  - une fiche de webcam s'ouvre à droite de la 3D sans qu'il l'ait demandée ;
  - un clic sur les autres caméras de la 3D ne fait rien ;
  - les livecams n'apparaissent pas sur la 3D.
- **Boutons inutiles :**
  - « Préparer / Suivre / Alerter » ne font rien ;
  - le choix du secteur n'apporte rien, puisque les secteurs se voient déjà ;
  - « Ajouter une caméra » ne sert à rien, puisque toutes les caméras devraient déjà y être.
- **Navigation :**
  - « Caméra » et « En direct » sont deux entrées séparées, alors qu'une livecam est une caméra ;
  - « Caméras » ouvre une caméra qu'il n'a pas choisie.
- **Direct :** il défile à environ 0,5 image par seconde, comme un diaporama.
- **Caméras manquantes :** il n'en voit que 3 sur 7, et il manque une livecam.

## Décision de Romuald
- **Accueil :** retirer la fiche affichée sans sélection (« je vois pas à quoi il sert »). Un clic sur n'importe quelle caméra, webcam ou livecam, doit marcher.
- **Boutons :** retirer Préparer / Suivre / Alerter, le choix du secteur et « Ajouter une caméra ».
- **Écran de choix :** « tu me laisses les choisir. Tu mets un écran qui me permet de les choisir… quelque chose de plus ergonomique. »
- **Direct :** « je veux un flux vidéo continu… quand je suis sur la page en direct, je veux avoir le flux en direct avec le suivi, le tracking propre ». Ailleurs, « un truc un peu bridé quand je ne suis pas sur cette page-là, ça il n'y a pas de souci ».
- **Couverture :** toutes les caméras de la station : 7 webcams et les 3 livecams.
- **Le reste :** « tu améliores tout » (ergonomie et interfaces).

## Application (par l'agent)

### Caméras (relevé de lesarcs.com, 17/12/2026)
- **Ce que liste le site :** 10 caméras, soit 7 webcams (Aiguille Rouge, Varet, Arcabulle, Arpette, SnowPark, Grizzly, Vanoise Express) et 3 livecams (Vagère, Arc 2000, Varet). ✅
- **Mont-Blanc :** il n'est plus sur la liste, et son image est figée depuis le 20/11. Il est mis en pause et retiré de l'affichage ; son historique est gardé.
- **Ajout au démarrage :** les 7 webcams sont créées si elles manquent, avec le nom, le lieu et la position du marqueur de la carte officielle.
- **Adresse lue :** pour chaque webcam, l'adresse du lecteur officiel `app.webcam-hd.com/lesarcs/<nom>`. Le service y lit l'image du jour en pleine résolution (règle de la fiche 0051).
  - Grizzly lisait l'ancienne image à 600 px, arrêtée au 16/12 à 14 h 16 UTC, alors que son lecteur montre l'image du jour. ✅
- **Varet (livecam) :** ajoutée au direct, en plus de Vagère et Arc 2000.
- **Premières mesures sur les images du jour :** Arcabulle 78, Arpette 41, Grizzly 10, Varet 7, Aiguille Rouge 6, Vanoise Express 0.

### Faux « image mal assemblée » sur SnowPark
- **Ce qui s'est passé :** l'image de SnowPark (3840 × 2160, une seule prise en grand angle) a été refusée avec un score de 0,18. Le seuil de la fiche 0052 avait été mesuré sur des panoramas cousus ; ici, ce sont les rambardes et les tables de la terrasse, au premier plan, qui se répètent.
- **Correction :** le test ne s'applique plus qu'aux panoramas, c'est-à-dire aux images au moins 2,5 fois plus larges que hautes. Les images de référence vont de 4,7 à 6,8 ; une image 16:9 n'est pas cousue, donc elle ne peut pas être mal cousue. Un test couvre ce cas.

### Navigation
Deux pages dans l'en-tête : **Station 3D** et **Caméras**.
- **Caméras :** un écran de choix, avec des filtres Toutes / Livecams / Webcams / À surveiller.
  - **Livecams :** image du direct rafraîchie toutes les 3 s, badge rouge « DIRECT », chiffre du tour.
  - **Webcams :** dernière image analysée, chiffre, état par rapport à la normale, heure de la mesure.
  - **Clic :** une carte ouvre le direct ou la fiche de la caméra, et un lien « ← Toutes les caméras » permet d'y revenir.
- **Accueil 3D :**
  - pas de fiche au départ ; elle s'ouvre au clic, se ferme avec la croix ou Échap, et l'adresse `/?cam=<id>` ouvre directement une caméra ;
  - les 10 caméras sont placées sur le relief, les livecams marquées « DIRECT » ;
  - la journée (mesurée et prévue) passe dans la fiche ;
  - la légende et l'aide sont posées dans la scène.
- **Clic sur la 3D, cause trouvée :** le contrôle de rotation capturait le pointeur, et la tige d'une étiquette pouvait couvrir l'étiquette voisine (SnowPark sur Grizzly). Les deux sont corrigés et vérifiés au navigateur sur Grizzly et Arc 2000. ✅
- **Retiré :** Préparer / Suivre / Alerter, le choix du secteur, « Ajouter une caméra », et le bouton « Zones » sur les caméras comptées sur toute l'image.

### Direct fluide
- **Constat :** l'ancien direct analysait 1,5 à 1,85 image par seconde, avec la carte graphique occupée à 11 %. Le goulot n'était donc pas le calcul : le direct ne montrait que les images analysées.
- **Lecture :** la vidéo est lue à son propre rythme, d'après l'horloge du flux (30 images par seconde sur YouTube).
- **Affichage :**
  - chaque image est montrée 0,25 s après sa lecture, avec les cadres de la dernière analyse ;
  - chaque cadre avance selon la vitesse de son suivi, pour rester sur la personne entre deux analyses.
- **Analyse :** toujours sur l'image la plus récente. Le détecteur reçoit l'image directement, en demi-précision sur la carte graphique : 31,6 ms au lieu de 40 ms en 1920 px.
- **Bridage :**
  - livecam regardée : autant d'analyses que possible ;
  - livecams non regardées : 3 analyses par seconde, sans fabriquer de vidéo ;
  - fiches et écran de choix : une image fixe toutes les 3 s.
- **Mesuré en direct sur Arc 2000, regardée (17/12, 10 h 08) :**
  - **30,2 images par seconde** reçues par le navigateur, au plus 55 ms entre deux images ;
  - **14,9 analyses par seconde**, contre 1,5 à 1,85 avant ;
  - les deux autres livecams restent à environ 3 analyses par seconde. ✅
- **Page du direct :** la vidéo prend la plus grande partie de la largeur.

### Vérifications
- **Tests :** 107 passent, dont la prise en charge de toutes les caméras, les rythmes regardé / non regardé, le déplacement des cadres entre deux analyses et le test réservé aux panoramas.
- **Navigateur :** accueil, clics, fiche webcam et fiche livecam, écran de choix, fiche Vanoise Express, direct Vagère et direct Arc 2000.

## Limites
- **Livecams de jour :** les vues avaient été apprises de nuit (fiche 0056). De jour, le carnet crée de nouvelles vues jusqu'à sa limite de 24, et le total du tour est gonflé (48 à Arc 2000). Un réapprentissage de jour est en cours ; voir le journal.
- **SnowPark et Grizzly :** leurs marqueurs officiels sont au même point 🔎. L'étiquette de SnowPark est montée plus haut pour rester lisible.
