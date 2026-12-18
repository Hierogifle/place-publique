# 0058 — Pilotage de la journée rétabli : attendu ± 2 écarts types de 8 h à 20 h, jalons d'ouverture, cadres colorés par certitude

- **Date :** 2026-12-17
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0057](0057-interface-refaite-toutes-les-cameras-direct-fluide.md) (interface refaite), [0055](0055-accueil-station-3d-sur-donnees-reelles.md) (accueil 3D), [0052](0052-image-mal-assemblee-pas-de-donnee.md) (image mal assemblée)

## Contexte
Romuald a testé la version de la fiche 0057 le 17/12 vers 10 h 30. Voici ce qu'il a relevé.
- **Pilotage disparu :** sous la 3D, il n'y a plus les alertes, les résumés, l'affluence totale de la station ni l'attendu du jour. « Pourquoi tu l'as enlevé ? Je t'ai pas demandé de l'enlever. »
- **Graphique :** il commence la veille à 14 h et affiche des heures comme « 19 h 55 et 47 secondes ».
- **Direct :** les cadres ne tombent pas sur les personnes, de « grosses traces orange » ne servent à rien, et l'image semble rafraîchie une fois par seconde.
- **Image des webcams :** les cadres sont très épais, deviennent jaunes au survol et peuvent être sélectionnés.
- **Fausses détections :** sur Arpette, des cimes et des rochers sont comptés comme des personnes ; sur Arcabulle, il voit de gros rectangles.

## Décision de Romuald
- **Cadres :** une couleur selon la certitude du modèle : « vert = 100 % et rouge le pire score ». Des cadres fins, qu'on ne peut pas sélectionner.
- **Pilotage :** « tu vas me les remettre » : sous la 3D, un résumé détaillé avec l'affluence totale de la station et ce qui est attendu ce jour-là, puis l'historique et les chiffres de chaque webcam.
- **Graphique de la journée :**
  - « ça commence à 8 h, ça finit à 20 h. Point. » ;
  - une attente estimée avec un écart type, puis la donnée réelle du jour, pour voir si on est dans la norme ;
  - au-dessus de 2 écarts types, alerte rouge : « il y a trop de monde » ; en dessous, alerte : « il n'y a personne ».
- **Jalons :** chercher sur Internet les horaires d'ouverture des Arcs et marquer les moments clés (ouverture, etc.) sur les graphiques.
- **Direct :** des cadres posés sur les personnes, sans les traits orange, et plus rapide.
- **Faux positifs :** retirer les cimes d'Arpette et les gros rectangles d'Arcabulle.
- **Ergonomie :** « se mettre à la place de quelqu'un qui gère la station. Qu'est-ce qu'il veut voir ? »

## Application (par l'agent)

### Pourquoi le pilotage avait disparu
Avec la fiche 0057, l'agent a laissé la 3D seule à l'écran et a retiré le bandeau de la journée et le suivi des caméras. Romuald ne l'avait pas demandé : c'était une erreur de l'agent. Le pilotage revient sous la 3D, plus complet qu'avant.

### Attendu et alertes (service.py)
- **Attendu à une heure donnée :**
  - pour chaque jour du même type déjà mesuré (semaine, repos, vacances), le niveau de ce jour à cette heure : les mesures à ± 30 min, pondérées par la distance ;
  - attendu = moyenne de ces jours, chaque jour pesant autant ;
  - écart type entre ces jours.
- **Plage normale :** de l'attendu moins 2 écarts types à l'attendu plus 2 écarts types (plancher à 0).
- **Choix proposés par l'agent :**
  - au moins 3 jours comparables, sinon « pas encore d'attendu » ;
  - si les jours du même type manquent, tous les jours ;
  - écart type au moins égal à la racine de l'attendu, et à 1 : avec 3 jours presque identiques, l'écart type serait proche de 0 et la moindre personne déclencherait une alerte ;
  - une alerte demande aussi un écart d'au moins 5 personnes.
- **Alertes :** « trop de monde » au-dessus de la plage, « trop peu » en dessous.
- **Remplacé :** l'ancienne alerte à 1,5 fois la normale et la bande « 8 jours sur 10 ».

### Jalons (horaires lus sur lesarcs.com le 17/12/2026)
Lus sur la page « Domaines et remontées mécaniques » (liste mise à jour le 17/12 à 3 h 04), rangés dans `configs/opening_hours_lesarcs.json`. Le service les lit avec `opening_hours()`.

| Remontée (caméra) | Ouverture | Dernière montée |
|---|---|---|
| Arcabulle | 9 h 05 | 16 h 20 |
| Grizzly | 9 h | 16 h 25 |
| Varet | 9 h 15 | 16 h 05 |
| Arpette | 9 h 10 | 16 h 20 |
| Aiguille Rouge | 9 h 45 | 15 h 35 |
| Snow Park (SnowPark) | 9 h 15 | 16 h 25 |
| Vagère | 9 h | 16 h 25 |
| Lanchettes (Arc 2000) | 9 h 05 | 16 h 15 |
| Station | 9 h | 16 h 25 ; pistes fermées vers 17 h |

- **Graphique d'une caméra :** jalons de sa remontée (ouverture, dernière montée), plus « pistes fermées » à 17 h.
- **Graphique de la station :** « ouverture des remontées », « dernières montées » et « pistes fermées ».
- **Vanoise Express :** absent de la page, il prend les horaires de la station.

### Graphique de la journée (static/js/daychart.js)
Un seul graphique sert partout : la fiche de l'accueil, la page d'une caméra, le pilotage et les mini-courbes du tableau.
- **Axe :** toujours de 8 h à 20 h, aujourd'hui seulement ; les heures s'écrivent « 9 h », « 16 h 25 ».
- **Ce qu'il montre :**
  - la plage normale en bande ;
  - l'attendu en tirets ;
  - le mesuré en trait plein, coupé quand la caméra ne répond pas ;
  - un point rouge sur « trop de monde », bleu-vert sur « trop peu » ;
  - les jalons et l'heure actuelle.
- **Survol :** mesuré, attendu et plage normale à cette heure.
- **Page d'une caméra :** un clic sur la courbe montre l'image de cette mesure.
- **Remplacé :** le graphique Chart.js, qui couvrait 24 h glissantes.

### Pilotage de la journée (sous la 3D)
- **Toute la station :**
  - les personnes comptées sur les 7 webcams, par quart d'heure, avec le dernier comptage de chaque webcam de moins de 45 min ;
  - l'attendu est la somme des attendus ; l'écart type est la racine de la somme des carrés. Ce calcul suppose les caméras indépendantes 🔎 (proposé par l'agent) ;
  - trois chiffres : comptées maintenant, attendu à cette heure, pic attendu de la journée (avec « déjà passé » quand il l'est).
- **À regarder maintenant :** les caméras en alerte, la consigne qui va avec, les caméras muettes, les dernières montées dans l'heure, les caméras où le monde attendu monte encore dans les 90 min (pic d'au moins 2 personnes au-dessus de l'attendu actuel), les caméras sans attendu.
- **Caméra par caméra :**
  - maintenant, attendu et plage normale, état et écart en écarts types, pic attendu, plus haut du jour, dernière image, courbe du jour ;
  - un clic sur un nom ouvre la caméra sur la 3D ;
  - les livecams y sont, sans attendu (pas d'historique).
- **Textes :** « D'habitude » devient « Attendu », sur toutes les pages.

### Cadres
- **Couleur :** de rouge à vert en passant par le jaune, selon la confiance du modèle, de 0,15 (le seuil le plus bas utilisé) à 0,9. Même échelle sur les images des webcams et dans le direct, avec une légende « peu sûr / sûr ».
- **Trait :** 1 pixel, quel que soit le zoom ; pas de survol, pas de sélection.

### Direct
- **Cadres décalés, cause trouvée :** l'image montrée a environ 0,25 s (7 images) de retard sur l'image analysée. Chaque image recevait les cadres de la dernière analyse, donc des positions futures.
- **Correction :** le service garde les 90 dernières analyses ; chaque image reçoit l'analyse faite sur elle-même, ou la plus récente faite avant elle.
- **Traits :** la ligne de comptage et les traînées ne sont plus dessinées. Les passages restent comptés.
- **Mesuré le 17/12 vers 10 h 50, page ouverte :**
  - 19,3 analyses par seconde sur Arc 2000 et 20,2 sur Vagère, contre 14,9 avec la fiche 0057 ✅ ;
  - sur une image du flux de Vagère en pleine taille, le cadre tombe sur la skieuse ✅.
- **Impression d'une image par seconde :** non reproduite ; le flux reste à environ 30 images par seconde (fiche 0057).

### Caméras sans réglage (Arpette, Varet, Aiguille Rouge, SnowPark, Vanoise Express)
- **Règle (proposée par l'agent) :** ces caméras n'ont ni zones ni seuil réglé. Sur elles, un cadre de moins de 40 pixels de haut demande une confiance d'au moins 0,5 ; un cadre plus grand, au moins 0,35.
- **Mesure de la règle sur les 216 images de référence** (comptages corrigés à la main, recouvrement d'au moins 0,3) :

| Règle | Personnes trouvées (rappel) | Cadres justes (précision) | Faux cadres |
|---|---|---|---|
| 0,25 partout (avant) | 82 % | 74 % | 4 485 |
| 0,40 partout | 72 % | 81 % | 2 736 |
| 0,50 partout | 65 % | 84 % | 1 982 |
| **moins de 40 px : 0,5 ; sinon 0,35 (retenue)** | **71 %** | **83 %** | **2 323** |
| moins de 30 px : 0,5 ; sinon 0,3 | 74 % | 82 % | 2 617 |

- **Vérifié en service :** depuis le redémarrage de 10 h 45, SnowPark et Varet n'ont plus aucun cadre sous 0,35, ni aucun petit cadre sous 0,5 ✅. Avant, une même mesure de Varet (10 h 16) avait 22 cadres sous 0,5.
- **Arpette :** la webcam n'a pas publié de nouvelle photo depuis 9 h 28 ; ses 41 « personnes » viennent de l'ancienne règle. Sur cette image, 27 des 41 cadres étaient sous 0,35 et 11 entre 0,35 et 0,5. La prochaine photo sera comptée avec la nouvelle règle.

### Arcabulle
- **Mesuré :** les 223 cadres de ses 30 dernières mesures. Le plus grand fait 7 % de la hauteur de l'image (36 pixels sur l'image affichée, haute de 512), ce qui correspond à une personne proche de la caméra. Aucun cadre aberrant.
- **Explication probable 🔎 :** les « gros rectangles » vus par Romuald étaient les anciens cadres, épais, grossis par le zoom et jaunes au survol. Ils sont maintenant fins.

### Reprise de l'historique (accord de Romuald : « Oui, lance-la »)
- **Fait :** `scripts/backfill_history.py`, du 12 au 16/12, de 8 h à 20 h, 7 webcams, une image au plus par quart d'heure, une requête toutes les 5 s. De 10 h 59 à 13 h 56. Base sauvegardée avant (`flowview_avant_reprise.sqlite`).
- **Résultat :** 895 images, 882 comptées, 12 écartées comme mal assemblées, 1 absente de l'archive (Vanoise Express, erreur 404).
- **Même source que le service ✅ :** la reprise et le service lisent la même image pleine résolution de l'archive (Varet 9 248 px, Arpette 16 958 px), avec le même modèle et les mêmes seuils. Sur Arcabulle le 16/12 : 87 à 13 h 51 dans l'archive, 176 à 14 h 22 en service, même ordre de grandeur.
- **Moyenne de la journée, en personnes :**

| Webcam | 12/12 (sam.) | 13/12 (dim.) | 14/12 | 15/12 | 16/12 | Plus haut |
|---|---|---|---|---|---|---|
| Arcabulle | 122 | 56 | 86 | 81 | 109 | 335 (12/12) |
| Arpette | 75 | 53 | 61 | 52 | 57 | 164 (12/12) |
| SnowPark | 12 | 9 | 14 | 16 | 20 | 71 (16/12) |
| Aiguille Rouge | 3 | 0 | 3 | 13 | 17 | 64 (16/12) |
| Grizzly | 5 | 10 | 9 | 9 | 9 | 50 (13/12) |
| Varet | 11 | 4 | 9 | 7 | 8 | 37 |
| Vanoise Express | 0 | 0 | 0 | 0 | 0 | 0 |

- **Vu à l'écran vers 14 h 30 ✅ :**
  - « Attendu à cette heure » sur les 7 webcams, d'après 3 jours de semaine (14 au 16/12) ; courbe attendue et plage normale sur toute la station et sur chaque caméra ;
  - **Varet en « trop de monde »** : 22 personnes pour 6 attendues (normal jusqu'à 13). Image regardée : une vingtaine de vraies personnes devant la gare du haut et sur la terrasse ✅ ;
  - **Arpette en « trop peu »** : 47 pour 86 attendues (normal à partir de 67). Image retéléchargée une fois en pleine résolution et regardée : les 47 cadres sont sur de vraies personnes (une file au télésiège, des skieurs), aucun sur un rocher ✅.
- **Corrigé en le regardant comme un exploitant :**
  - l'axe montait à 1 000 pour des courbes à 450 : les graduations sont plus fines (600 ici) ;
  - « Attendu à cette heure 314 » à côté de « Pic attendu 313 » se contredisaient : le pic montré est maintenant celui de la journée, marqué « déjà passé » s'il l'est (station, fiche caméra, tableau) ;
  - « À regarder maintenant » listait un pic pour chaque caméra : il ne garde que celles où le monde attendu monte encore.
- **Faux « mal assemblée » sur Arpette :** 10 de ses 99 images, propres, étaient écartées. Corrigé dans la fiche 0052 (copie cherchée entre 15 et 55 % de la hauteur), puis les 12 images écartées ont été recomptées : 11 sur 12 sont maintenant comptées, en remplacement de leur « pas de donnée ».
  - **De jour, Arpette :** le score tombe à 0,000 ; comptes 92, 81, 64, 73 (15/12, de 11 h à 12 h 40) et 48 (16/12 à 13 h 50) ✅.
  - **De nuit :** les images d'Arpette du 12/12 après 18 h 45 passent juste sous le seuil (0,106 à 0,119). Celle de 18 h 09 reste écartée (0,127, copie supposée 52 % plus bas) 🔎 : la marge est mince sur les images sombres, après la fermeture des pistes.
  - **Vanoise Express :** ses 2 images (14/12 à 19 h 04, 16/12 à 17 h 34) sont comptées, à 0.
  - **À regarder 🔎 :** Arpette compte 9 personnes le 14/12 à 18 h 13, une heure après la fermeture des pistes. Image non regardée.

### Vérifications
- **Tests :** 110 passent (111 après la correction de la fiche 0052, le 17/12 après-midi). Les nouveaux portent sur la règle des caméras sans réglage, le test réservé aux panoramas, l'analyse propre à chaque image du direct, les couleurs, les alertes à 2 écarts types, l'attendu, l'axe de 8 h à 20 h et les horaires lus. ruff ne signale rien.
- **Navigateur :**
  - accueil avec le pilotage ;
  - clic sur un nom du tableau, qui ouvre la caméra sur la 3D ;
  - fiche de Grizzly avec ses jalons ;
  - page d'Arcabulle avec cadres fins et courbe de 8 h à 20 h ;
  - direct d'Arc 2000 et de Vagère.

## Limites
- **Attendu sur peu de jours :** 3 jours de semaine seulement. L'écart type estimé sur 3 jours est fragile, d'où des alertes faciles (Varet : 6 ± 3, donc 22 = +4,9 écarts types). Il se stabilisera avec les jours. Le samedi et le dimanche n'ont qu'un jour chacun : faute de 3 jours comparables, l'attendu les mélange avec tous les jours. Les vacances de Noël n'ont encore aucun jour.
- **Vanoise Express :** sa webcam filme la vallée de loin. Aucune personne n'y est visible à cette distance (0 sur 115 images, vu à l'œil). Le 0 est juste, mais cette caméra ne peut rien compter. À décider par Romuald.
- **Livecams :** pas d'historique, donc pas d'attendu.
- **Horaires :** lus le 17/12. Ils changeront pendant la saison (vacances, printemps), il faudra les relire.
- **Règle des caméras sans réglage :** mesurée sur les images de référence d'Arcabulle, Grizzly et Mont-Blanc, pas sur Arpette ni sur les autres 🔎.
- **Vues des livecams de jour (fiche 0057) :** pas encore réapprises.
