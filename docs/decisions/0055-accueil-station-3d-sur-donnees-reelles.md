# 0055 — L'accueil devient la station en 3D, sur les vraies mesures : alertes au-dessus et en dessous, journée prévue, image zoomable avec ses cadres

- **Date :** 2026-12-16
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0015](0015-maquette-3d-et-ecran-crm.md) (maquette 3D et écran CRM), [0048](0048-normale-par-type-de-jour.md) (normale par type de jour), [0054](0054-livecams-youtube-en-direct.md) (livecams en direct)

## Contexte
La maquette 3D de la station a été faite au début du projet (fiche 0015). On peut y faire pivoter la station et cliquer sur les caméras, et elle montre les remontées mécaniques et les pistes. Mais elle tournait sur des chiffres inventés. Le service, lui, ouvrait sur un tableau de bord en liste.

## Décision de Romuald
« Je lance le serveur, je vais sur le CRM, je peux cliquer sur les caméras que je veux visionner, comme on avait fait au début, le CRM 3D de la station. » Il veut :
- sur la page d'accueil, de petites alertes : « attention, là il y a beaucoup de monde, là il y a moins de monde » ;
- au clic sur une caméra, la journée prévue, les chiffres réels et l'image, dans laquelle il peut zoomer, « même si c'est la vidéo » ;
- sur les webcams photo, montrer à l'utilisateur tous les cadres et les zones mesurés et annotés.

Il rappelle que « l'ébauche a été faite au tout début du projet » : on repart donc de la maquette 0015.

## Application (par l'agent)
- **Accueil `/` :** c'est la maquette 0015, branchée sur le service.
  - Le relief et les remontées viennent des mêmes données que la maquette : relief Terrarium (AWS) et OpenStreetMap (ODbL), avec leur attribution.
  - Chaque caméra est posée à sa vraie position : les 3 webcams d'après `docs/sources.md`, les livecams d'après le site des Arcs.
  - Les chiffres sont relus toutes les 30 s (`/api/station`), et toutes les 2 s pour la livecam ouverte.
  - Le tableau de bord en liste reste sur `/camera`. Une installation sans caméra ouvre toujours la page d'accueil vide.
- **Alertes :**
  - **Au-dessus de la normale** (déjà là) : au moins 1,5 fois la normale et au moins 5 personnes de plus.
  - **En dessous de la normale** (nouveau, règle symétrique) : au plus 2/3 de la normale et au moins 5 personnes de moins. En dessous de cet écart, on ne dit rien.
  - Ces deux états apparaissent en tête de l'accueil (compteurs), sur la carte (couleur de la pastille) et dans le tableau de bord.
- **Journée prévue :** pour chaque créneau de 15 min, de 8 h à 18 h, c'est la normale des jours du même type (fiche 0048) avec sa fourchette. Ce n'est pas un modèle de prévision, c'est « d'habitude à cette heure ».
  - Elle est dessinée en bande derrière la courbe du jour, sur l'accueil et sur la fiche caméra (en pointillé pour la suite du jour). Le pic prévu est signalé.
  - Il faut au moins 3 jours du même type. Avant cela, la page le dit : « pas encore assez de jours ».
- **Cadres et zones :**
  - Chaque mesure garde maintenant ses cadres : position en fraction de l'image, confiance et zone de chaque personne. L'image est enregistrée nette, sans cadre dessiné dessus. La page dessine les cadres par-dessus, donc ils restent fins au zoom.
  - Les zones de comptage annotées sont lues depuis le fichier des zones (`/api/zones/<caméra>`).
  - Deux boutons, « Cadres » et « Zones », les montrent ou les cachent.
  - Les mesures faites avant ce changement ont leurs cadres dessinés dans l'image, et la page le précise.
- **Zoom :** la même visionneuse sert à l'accueil, à la fiche caméra et au direct.
  - On zoome avec la molette (après un clic sur l'image, pour que la page défile normalement), un double clic, les touches + et −, ou les boutons ; on se déplace en faisant glisser l'image ; un bouton passe en plein écran.
  - Sur la vidéo du direct, le zoom marche aussi. Les cadres y sont dessinés par l'analyse.
- **Vérifié :**
  - Au navigateur, le 16/12 vers 23 h 20 : la carte, les pastilles, le panneau, les zones de Grizzly sur l'image, le zoom ×3,8 avec cadres fins, et la fiche caméra.
  - Tests : prévision créneau par créneau, alerte « en dessous », cadres enregistrés et image restée nette, `/api/station` et `/api/zones`, page d'accueil. 99 tests passent (103 avec la fiche 0056).

## Options écartées
- **Dessiner les cadres dans l'image enregistrée :** ils deviennent épais et flous quand on zoome, et on ne peut pas les cacher.
- **Une vraie prévision (modèle) :** l'historique ne compte que quelques jours. La normale des jours du même type est honnête et déjà calculée.

## Conséquences
- **De nuit et les premiers jours,** la carte montre surtout « normale à venir ». Les alertes et la journée prévue n'apparaissent qu'avec 3 jours du même type.
- **Données de la carte :** `arcs-data.js` pèse 258 Ko. Il est servi une fois, puis mis en cache par le navigateur.

## Sources
- Fiche 0015, `.agents/stylescapes/maquette.html`.
- Relief : tuiles Terrarium (AWS Open Data). Remontées et pistes : © contributeurs OpenStreetMap (ODbL).
