# Point d'avancement — FlowView · Place Publique

*État au 2026-12-16. Ce document sert à se recadrer et à faire le point avec le formateur. ✅ = vérifié ; 🔎 = supposé ou pas encore mesuré.*

## 1. En une phrase
FlowView compte les personnes sur trois webcams panoramiques des Arcs (Arcabulle, Grizzly, Mont-Blanc), zone par zone, toutes les 5 minutes. Il stocke les comptes, les compare aux jours du même type, affiche une courbe et une alerte, et garde l'image analysée 24 h, sans flou (fiche 0046).

## 2. Où on en est, palier par palier

| Palier | Critère du sujet | État |
|---|---|---|
| **1 · Comptage mesuré** | Jeu de référence figé, vérité terrain à la main, baseline, MAE et biais, 10 pires images, seuil écrit avant les résultats, notebook reproductible | ✅ **Fait.** Les 5 seuils sont tenus sur la moitié test, après l'étape 1.8 |
| **2 · Service de bout en bout** | Ajouter une webcam depuis l'interface, une série d'au moins 48 points, couper la source et voir le trou | ✅ **Critère tenu.** Démo : 54 mesures, 50 réussies, 4 « pas de donnée », 4 alertes |
| **3 · Fiabiliser et cadrer** | Tests, Docker, CI verte, `conformite.md`, `architecture.md`, veille Q5 à Q8 | 🟡 **Presque.** Tests, Docker, CI, `conformite.md` et `architecture.md` sont faits ; reste à signer la veille (auteurs de chaque question) |
| Extensions | Mode direct avec suivi, maquette 3D, etc. | 🟡 **Mode direct construit** (fiche 0049) : suivi des personnes sur une vidéo, passages comptés, page « En direct ». Vérifié sur un panoramique d'image réelle, pas encore sur une vraie vidéo de station. Maquette 3D pas commencée |

## 3. Ce qu'on a fait

### 3.1 Les données et la vérité terrain
- **Caméras :** trois webcams panoramiques des Arcs, de 12 000 à 18 000 px de large. Les sources et les conditions d'utilisation sont dans `docs/stations.md` et `docs/sources.md`.
- **Jeu de référence figé :** **240 images**, environ 80 par caméra, tirées selon un plan écrit à l'avance (`configs/reference_lesarcs.json`) :
  - **moments :** matin, midi, après-midi, crépuscule et nuit ;
  - **affluence :** haute, moyenne ou basse, d'après le calendrier ;
  - **traçabilité :** source et empreinte SHA-256 de chaque image. Les images ne sont pas dans Git, à cause des droits (fiche 0021).
- **Zones de comptage :** chaque piste est découpée en zones (AOI). Une personne compte dans la zone où sont ses pieds (fiches 0033 et 0034).
- **Vérité terrain, à la main dans CVAT :**
  - **Séance A :** 24 images, comptées d'abord à l'aveugle pour mesurer le biais d'ancrage.
  - **Séance B :** 216 images, pré-annotées par un modèle fort (YOLO26x) puis corrigées. La correction a donné 15 664 points.
  - **Contrôle :** Romuald a contrôlé 10 images tirées au sort (fiche 0037).
  - **Total :** **17 731 personnes dans les zones**, dont 1 194 marquées « incertain ».
- **Défaut trouvé et corrigé :** des morceaux de zones avaient été grisés par erreur pendant la séance B. On compare maintenant sur les seules parties annotées (fiche 0039).

### 3.2 Le modèle : comment on l'a amélioré, étape par étape
Chaque étape part d'une hypothèse, a une mesure, et se juge sur les seuils S1 à S5 écrits **avant** le premier lancement (fiche 0026).

| Étape | Hypothèse | Résultat |
|---|---|---|
| Baseline, image entière à 640 px | Le modèle COCO suffit tel quel | ❌ Il ne voit presque personne : biais de −96 %. Réduit à 640 px, un panorama de 18 000 px rend les skieurs hauts de 1 à 2 px |
| Image entière à 1 280 px | Plus de résolution aide | ❌ Biais de −82 % |
| Tuiles de 1 280 px | Découper le panorama rend aux personnes leur taille réelle | 3 seuils sur 5. Biais de −16 % et fausses détections la nuit |
| **Diagnostic** | Le sous-comptage vient des skieurs lointains | Rappel de **11 % sous 10 px**, 49 % entre 10 et 20 px, 97 % au-delà de 80 px. Corrélation erreur / taille : −0,49 |
| **Tuiles de 640 px agrandies deux fois, limitées aux zones** (étape 1.8) | Agrandir rend les skieurs lointains visibles | Le sous-comptage disparaît |
| **Seuil de confiance par caméra**, réglé sur une moitié des images et jugé sur l'autre | Grizzly a des faux positifs propres à la caméra | Ce sont de **petits sapins isolés** sur la neige. Un seuil plus haut à Grizzly les écarte |
| **S5 redéfini** (décision de Romuald, fiche 0041) | Au crépuscule, il y a de vrais skieurs | S5 compte maintenant les détections **en trop** par rapport au nombre vrai |
| **YOLO26s au lieu de YOLO26n** (fiches 0044 et 0045) | Un modèle plus gros compte mieux sans réentraînement | Les petites scènes et les foules s'améliorent (S2 1,13 → 0,67, S4 9,4 % → 5,2 %) ; un cycle des 3 caméras tient en 142 s sur processeur |

**Résultat du service (YOLO26s, fiche 0045), sur la moitié test que le réglage n'a jamais vue,** avec l'intervalle de confiance à 95 % quand il est calculé :

| S1 erreur médiane ≤ 20 % | S2 MAE ≤ 1,5 | S3 biais ±10 % | S4 forte affluence ≤ 25 % | S5 excès la nuit ≤ 0,5 |
|---|---|---|---|---|
| 6,2 % [4,8 ; 8,4] ✅ | 0,67 [0,20 ; 1,20] ✅ | −1,2 % ✅ | 5,2 % ✅ | 0,26 [0,04 ; 0,52] ✅ |

Avec YOLO26n (fiches 0042 et 0043) : 8,1 %, 1,13, +0,8 %, 9,4 %, 0,22.

### 3.3 Le modèle tel qu'il est configuré (fiche technique)
| Élément | Valeur |
|---|---|
| Modèle | YOLO26s (Ultralytics), pré-entraîné sur COCO, **sans fine-tuning** ; classe `person`. YOLO26n jusqu'à la fiche 0045 |
| Découpage | Tuiles de 640 px, chevauchement de 25 %, agrandies à 1 280 px. Seules les tuiles qui touchent une zone sont traitées |
| Fusion des tuiles | Une boîte coupée par le bord d'une tuile est ignorée, puis les doublons sont fusionnés (NMS, IoU 0,5) |
| Seuils de confiance | Arcabulle 0,20 · Grizzly 0,15 · Mont-Blanc 0,15 · 0,25 hors des heures d'exploitation (9 h 00 à 16 h 30), fiche 0045 |
| Règle de comptage | Pieds de la boîte (bas-centre) dans une zone |
| Coût (processeur i7-13620H, 8 threads, chemin du service) | Un cycle des 3 caméras en 142 s pour 300 s de budget (`notes_cpu.md`) |
| Réglages | `configs/detector.json` |

### 3.4 Le service (palier 2)
- **API Flask, base SQLite et planification APScheduler :** une mesure toutes les N secondes par caméra, avec 3 essais. Une caméra muette donne « pas de donnée », jamais zéro.
- **Front :**
  - ajouter une caméra (URL, nom, lieu, zones, classes) ;
  - dernière image annotée, sans flou, gardée 24 h (fiche 0046) ;
  - courbe de la journée et normale de l'heure ;
  - **alerte** quand le compte atteint au moins 1,5 fois la normale, avec au moins 5 personnes de plus.
- **Sécurité :**
  - les adresses locales et privées sont refusées, et la connexion se fait à l'adresse vérifiée ;
  - les envois depuis un autre site sont refusés ;
  - un mot de passe facultatif est disponible.
- **En direct depuis le 16/12 :** le service tourne sur les 3 vraies webcams des Arcs. Arcabulle est lu en pleine résolution sur le lecteur officiel, car l'image publique de 600 px fait sous-compter de 71 % (fiche 0051).
- **Démo de secours, sans réseau :**
  - `python scripts/demo.py` (rejeu du jeu de référence) ;
  - `docker compose --profile demo up`.

### 3.5 L'ingénierie
- **Tests :** 89 tests automatiques. La CI GitHub lance les tests et construit l'image Docker, et elle est verte.
- **Docker :** `Dockerfile` et `docker-compose.yml`, sur processeur seul. L'image pèse 2,6 Go.
- **Git :** 12 PR fusionnées dans `dev` ; les PR #13 à #18 attendent d'être fusionnées dans l'ordre.
- **Traçabilité :** 53 fiches de décision (`docs/decisions/`), un journal et un carnet par palier.
- **Reproductibilité :** le notebook `notebooks/01_baseline.ipynb` se régénère et se rejoue. Les détections relancées sur 12 images tirées au sort sont identiques au cache (12/12).

## 4. Ce qu'on a oublié ou pas encore fait (vérifié dans le dépôt)
| Oubli | Pourquoi c'est important |
|---|---|
| **Auteurs de la veille non indiqués** | Chacun doit rédiger et défendre au moins 2 questions. La veille v2 (16/12) contient nos chiffres et les décisions récentes, mais la colonne « Auteur » dit toujours « à fixer » |
| **Validation en direct commencée le 16/12, pas finie** | La précision à 600 px est mesurée (Arcabulle −71 %, d'où la fiche 0051). Reste le jeu « terrain » : plusieurs jours de direct comptés à la main |

## 5. Ce qui reste à faire, par priorité

### Priorité 1 · Ce que la note et la soutenance exigent
1. ✅ **Fait :** PR #13 à #18, empilées. Il reste à les fusionner dans l'ordre vers `dev`, en reciblant chacune vers `dev` après la précédente ; la CI ne tourne qu'à ce moment-là.
2. ✅ **Fait le 2026-12-15 (fiche 0043) :** notebook `02_statistiques`, avec des graphiques et des tests. Il reste des images presque vides à ajouter pour assurer S2. Le plan d'origine :
   - **Comptage, image par image et zone par zone :**
     - nuage « compté contre vrai » avec la droite y = x ;
     - corrélations de Pearson et de Spearman, et R² ;
     - **graphique de Bland-Altman** : biais et limites d'accord à 95 % ;
     - **intervalles de confiance par bootstrap** sur S1 à S5 ;
     - **test de Wilcoxon apparié** pour savoir si le gain d'une configuration sur l'autre est significatif.
   - **Par zone (AOI) :**
     - erreur et biais de chaque zone ;
     - corrélation compté / vrai par zone ;
     - **matrice zone vraie × zone attribuée**, pour vérifier que les personnes tombent dans la bonne zone ;
     - contrôle que les zones ne se chevauchent pas ;
     - superposition des zones sur une image floutée de chaque caméra.
   - **Les boîtes sont-elles au bon endroit :**
     - appariement de chaque détection à un point vrai (méthode hongroise) ;
     - **précision, rappel et F1** par caméra, par taille et par zone ;
     - **courbe précision-rappel** selon le seuil ;
     - distance entre les pieds détectés et le point vrai ;
     - **carte de chaleur des faux positifs et des oubliés**.
   - **Robustesse :** erreur selon le moment, la météo, l'affluence et la caméra.
3. ✅ **Fait le 2026-12-15 (fiche 0044) :** MLflow, avec 7 configurations comparées dans le notebook 03 (comptage, mAP, temps sur carte graphique et sur processeur), et `notes_cpu.md`. Romuald a choisi YOLO26s pour le service (fiche 0045).
4. ✅ **`conformite.md` (fiche 0046) et `architecture.md` (fiche 0047, production en edge validée par Romuald) faits.**
5. **Veille :** chacun signe au moins 2 questions. ✅ v2 faite par l'agent le 16/12 : Q2 a nos chiffres (dont RT-DETR-l, meilleur AP mais comptage deux fois pire), Q4 le schéma de ce qui tourne, Q5 ce qui est fait, Q7 le point ouvert tranché par la fiche 0046.
6. ✅ **Règle de conservation des images (fiche 0046) :** images analysées gardées 24 h, sans flou, puis effacées ; décomptes gardés.
7. **Soutenance :** ✅ README final fait le 16/12 (résultats mesurés, lancement depuis un clone vierge, réglages, limites). Support de soutenance refait le 16/12 en version scientifique (fiche 0050 révisée) : 33 diapositives avec notes d'orateur, à relire par Romuald. La démo se fait en direct sur les 3 webcams réelles (fiche 0051) ; reste à la répéter. Chacun doit pouvoir expliquer chaque module.

### Priorité 2 · Ce qui rend le produit vraiment utile
1. 🟡 **Une normale lissée et réaliste.** ✅ Fait le 16/12 (fiche 0048) :
   - par type de jour : semaine, week-ends et fériés, vacances scolaires (zones A, B et C, Belgique, Pays-Bas, Angleterre) ;
   - lissée : mesures à moins de 30 minutes de la même heure, les plus proches pesant plus ;
   - avec une fourchette « 8 jours sur 10 » (10e et 90e centiles), affichée en chiffres et en bande sur la courbe.

   Reste : le démarrage à froid par le niveau d'affluence du calendrier (aujourd'hui, la normale reprend tous les jours tant qu'il y a moins de 3 jours du même type) et les vacances 2025-2026 des pays étrangers.
2. **Une journée plus longue que l'ouverture.** Pisteurs et dameurs travaillent du **lever au coucher du soleil**, calculés pour Les Arcs. La courbe et le seuil de confiance suivraient ces heures, et non plus une plage fixe.
3. **Une visionneuse d'image avec zoom :**
   - zoom et déplacement sur l'image floutée en pleine résolution ;
   - zones, boîtes et compte par zone affichables ou masquables ;
   - un clic sur une zone donne son détail.
   - Elle permet de contrôler à l'œil que chaque boîte est sur une personne.
4. ✅ **Modèle plus gros, sans entraînement :** fait (fiches 0044 et 0045). YOLO26s est en service ; YOLO26m compte mieux mais dépasse le budget sur processeur.
5. **Validation terrain :** quelques jours sur les webcams en direct, comptés sur un échantillon et jamais utilisés pour régler.

### Priorité 3 · Le projet vitrine (LinkedIn, stations)
1. **Fine-tuning ciblé :** adaptation au domaine, avec les sapins comme exemples négatifs et les skieurs lointains comme positifs.
   - **Données :** sur un jeu d'entraînement **séparé** du jeu de référence ; sinon, le résultat est faussé.
   - **Suivi :** comparé dans MLflow.
   - **Justification :** l'énoncé le réserve aux classes manquantes, donc il faut l'argumenter comme une adaptation au domaine.
2. 🟡 **Mode direct avec suivi :** ✅ construit le 16/12 (fiche 0049), des passages par minute en plus de l'occupation. Reste : le vérifier sur une vraie vidéo de station (marche, croisements, groupes).
3. **Maquette 3D de la station**, avec l'affluence par zone.
4. **README en anglais, vidéo de démo de 60 s et page de présentation**, avec les résultats mesurés et la protection de la vie privée mises en avant.
5. **gunicorn et test de charge ; indicateurs de dérive suivis dans MLflow.**

## 6. Questions fréquentes

**Y a-t-il des hyperparamètres YOLO à régler, ou seulement le fine-tuning ?**

Il y a deux familles :
- **À l'utilisation, sans entraînement.** C'est là qu'était le gros gain. Point au 17/12/2026 :
  - ✅ taille et agrandissement des tuiles : 1 280 px contre 640 px agrandies deux fois (fiche 0041) ;
  - ✅ seuil de confiance par caméra : grille de 0,15 à 0,70, réglé sur une moitié des images, jugé sur l'autre (fiches 0041 et 0045) ;
  - ✅ taille du modèle : YOLO26n, s, m et RT-DETR-l comparés (fiches 0044 et 0045) ;
  - ✅ règle plus stricte pour les petites boîtes des caméras sans réglage (fiche 0058) ;
  - ❌ chevauchement des tuiles (fixé à 0,25), seuil de fusion des doublons (NMS, IoU fixé à 0,5) et augmentation au test (`augment=True`) : fixés, jamais mesurés.
- **À l'entraînement, seulement avec un fine-tuning :** nombre d'époques, taux d'apprentissage, taille de lot, augmentations (mosaïque, couleurs pour l'éblouissement de la neige), couches gelées.

**Recommandation :** d'abord la taille du modèle, qui ne demande aucun entraînement, puis un fine-tuning seulement s'il reste un défaut mesuré, comme les sapins.

**Pourquoi ne pas mesurer la précision des boîtes avec la mAP ?**

Notre vérité terrain est faite de **points** (un par personne), pas de boîtes dessinées à la main. On mesure donc la localisation par appariement entre les points et les détections : précision, rappel, F1 et distance. Une mAP demanderait de dessiner les boîtes à la main sur un échantillon.
