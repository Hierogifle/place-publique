# Palier 1 · Un comptage mesuré — protocole et carnet

*Méthode (fiche [0019](decisions/0019-socle-periodique-puis-temps-reel.md)) : une étape à la fois. Avant chaque étape, on écrit **l'hypothèse**, **la mesure** et **le critère de passage**. On ne passe à l'étape suivante que lorsque le critère est atteint, et le résultat est noté ici, daté. Les choix qui en découlent vont dans [decisions/](decisions/README.md).*

**Critère de validation du sujet :**
- un notebook reproductible produit le tableau d'erreurs par classe sur le jeu de référence ;
- un seuil d'acceptabilité par classe est écrit et justifié par l'usage (à titre indicatif : erreur relative médiane ≤ 20 % sur les classes principales).

| Étape | Hypothèse | Mesure | Critère de passage | État |
|---|---|---|---|---|
| **1.1 Sources** | Il existe des images de **notre contexte** (vues de webcams de station, avec et sans foule, jour, nuit, météo variée), utilisables légalement pour un projet d'école | Liste des sources avec licence ou autorisation vérifiée ; couverture caméra × moment × météo × affluence | Au moins une source utilisable dans le cadre pédagogique (fiche 0021) qui couvre 3 caméras et des scènes chargées | ✅ faite |
| **1.2 Jeu de référence figé** | ≥ 100 images variées suffisent à mesurer l'erreur avec une précision utile | Nombre d'images par strate ; doublons quasi identiques écartés (empreinte perceptuelle) | `data/reference/manifest.csv` versionné (fichier, source, date, licence, SHA-256) ; chaque strate ≥ 10 images ; plus jamais modifié | ✅ faite (240 images de référence) |
| **1.3 Seuil d'acceptabilité** | L'usage (niveaux d'affluence affichés, seuil d'alerte) fixe l'erreur tolérable | Écart entre deux niveaux d'affluence, par classe | Seuil écrit dans `docs/evaluation.md` et **commité avant le premier lancement de la baseline** : l'horodatage Git prouve qu'on ne l'a pas ajusté aux résultats | ✅ faite (fiche 0026, avant tout modèle) |
| **1.4 Vérité terrain** | On peut compter à la main de façon fiable | Guide de comptage (qui compte : personne partielle, sur un siège, au loin…) ; **10 images comptées deux fois** pour mesurer l'écart entre deux comptages | ≥ 50 images comptées par classe ; écart entre deux comptages < seuil de 1.3 | ✅ 240 images (`ground_truth.csv`) ; contrôle de 10 images par Romuald en cours (fiche 0037) |
| **1.5 Baseline** | YOLO26n pré-entraîné (COCO), sans fine-tuning, atteint le seuil sur `person` | MAE, biais, erreur relative médiane, par classe et par tranche de densité ; en 640 puis 1280 px | Tableau produit par `notebooks/01_baseline.ipynb` ; comparaison avec le seuil | ✅ mesurée : image entière ❌ ; par tuiles, 3 seuils sur 5 ; après l'étape 1.8, **les 5 seuils sur la moitié test** (fiche 0041) |
| **1.6 Analyse des erreurs** | Les erreurs ont des causes nommables (petite taille, foule serrée, contre-jour…) | Les 10 pires images, classées par cause | Une cause dominante identifiée et une piste pour le palier suivant | ✅ cause dominante : la taille |
| **1.7 Reproductibilité** | Un clone vierge redonne le même tableau | Relance complète du notebook | Mêmes chiffres à la décimale près | ✅ détections identiques à la relance (12/12) |

---

## Carnet

### 2026-11-17 · Étape 1.1, premier passage
Sources vérifiées : voir [sources.md](sources.md).

**Fait marquant :** les webcams des Arcs sont servies par webcam-hd / Trinum avec une **archive quotidienne depuis le 1er octobre 2025** ✅ (liste des dates relevée dans le lecteur officiel, caméra Arcabulle). Toute la saison 2025-2026 est donc consultable, vacances de février comprises. Ça pourrait lever le risque n°1 du projet (pas de foule avant le 12/12). On aurait des images de **notre** contexte exact, comme le demande le sujet, au lieu de jeux publics mal assortis (les jeux « skieurs » de Roboflow sont surtout des plans serrés de course 🔎).

**Mais :** les mentions légales de lesarcs.com interdisent toute reproduction sans autorisation écrite ✅. Il faut donc **demander l'autorisation** (brouillon dans [sources.md](sources.md)) avant de constituer le jeu de référence à partir de cette archive. Je n'ai rien téléchargé de l'archive.

**Décision à prendre (Romuald) :** demander l'autorisation aux Arcs et à webcam-hd, et en attendant soit patienter, soit avancer avec les jeux publics. Si la réponse est oui, la fiche 0016 (données en trois temps) sera à réviser.

### 2026-11-18 · Étape 1.1, droits tranchés
Romuald : pas de demande d'autorisation, le cadre pédagogique et la règle du sujet suffisent ; la question va dans les **limites réglementaires** (→ [0021](decisions/0021-webcams-usage-pedagogique-sans-autorisation.md)). Garde-fous : environ 150 images, accès normaux seulement, rien dans Git, rien de publié sans flou, source citée, suppression en fin de projet.

**Reste pour fermer 1.1 :** regarder ce que montre chaque caméra des Arcs en journée de février (files, terrasses, front de neige ?) pour choisir les 3 caméras du jeu de référence.

### 2026-11-18 · Étape 1.1, revue des 9 caméras
Les 6 webcams vues ce matin en plein jour (images publiques du site), les 3 livecams sur leur page. Le cadrage d'une caméra fixe ne change pas entre novembre et février : on peut choisir sur la vue d'aujourd'hui.

| Caméra | Ce qu'elle montre | Pour le jeu de référence (archive) | Pour le mode direct |
|---|---|---|---|
| **Arcabulle** (webcam) | 360°, arrivée de télésiège, terrasse | **Oui** | — |
| **Mont-Blanc** (webcam) | 360°, gare de télésiège et piste | **Oui** | — |
| **Grizzly** (webcam) | Gare de télésiège, zone de départ | **Oui** | — |
| Varet (webcam) | Gare et terrasse à 2 600 m, objectif en partie givré | Réserve | — |
| Arpette (webcam) | Objectif givré, cadrage inconnu | À revoir dans l'archive | — |
| Aiguille Rouge (webcam) | Sommet, objectif givré, peu de monde | Non | — |
| **Vagère** (livecam) | Départ de télésiège, 720p, plus proche | Pas d'archive | **Oui, n°1** |
| **Arc 2000** (livecam) | Front de neige, piétons au pied des résidences | Pas d'archive | **Oui** |
| Varet (livecam) | Brouillard ce jour | — | À revoir |

**Proposition :** jeu de référence sur **Arcabulle, Mont-Blanc et Grizzly**, environ 50 images chacune, avec Varet en réserve. Ce sont des panoramas de 600 px de haut : les personnes y feront de 5 à 40 px. C'est le risque principal de la baseline, à mesurer dès l'étape 1.5 (640 px, 1280 px, tuiles).

**Pas encore vérifié :** la présence de foule dans l'archive de février. Le calendrier du lecteur officiel ne répond pas à mes clics : il faut regarder à la main un samedi des vacances (par exemple le 14/02/2026, vers 11 h).

### 2026-11-18 · Étape 1.1 close
- **Caméras retenues** (→ [0022](decisions/0022-jeu-de-reference-archive-des-arcs.md)) : Arcabulle, Mont-Blanc, Grizzly ; Varet en réserve. Image témoin choisie par Romuald : **14/02/2026 à 12 h 05**.
- **Critère de passage de 1.1 :** atteint. Il y a une source utilisable dans le cadre pédagogique (fiche 0021), sur 3 caméras, avec la saison 2025-2026 complète.
- **Vidéo :** après la baseline sur images (le suivi dépend du détecteur). Sources repérées dans [sources.md](sources.md) § 3 bis : MOT17 / MOT20 pour mesurer le suivi, extraits Pexels pour notre contexte.

**Étape suivante : 1.2, figer le jeu de référence.** Il faut d'abord écrire la grille des strates (caméra × moment × météo × affluence) et la règle anti-doublons, avant de choisir la moindre image.

---

## Étape 1.2 · Figer le jeu de référence : protocole (écrit le 18/11/2026, avant tout choix d'image)

**Hypothèse :** 150 images tirées au hasard dans des strates définies à l'avance représentent la saison. Elles permettent de mesurer l'erreur de comptage sans biais de sélection : personne ne choisit de « belles » images.

**Le tirage** (`configs/reference_lesarcs.json` → `data/reference/sampling_plan.csv`, graine 20261118, reproductible) :
- **Période :** saison 2025-2026, du 13/12/2025 au 25/04/2026 🔎 (clôture annoncée le 25 ou le 26/04 selon les sources).
- **3 caméras × 50 images**, plus 10 images de réserve par caméra :

| Strate | Par caméra | Définition (indicateur de calendrier, contrôlé ensuite par les comptages) |
|---|---|---|
| Affluence haute | 14 | Deux zones scolaires en vacances en même temps : 27/12 → 03/01 et 14/02 → 01/03 |
| Affluence moyenne | 13 | Autres jours de vacances (toutes zones) et week-ends hors vacances |
| Affluence basse | 13 | Jours de semaine hors vacances |
| Nuit (hors exploitation) | 5 | 22 h → 5 h : scène vide, pour mesurer les **fausses détections** |
| Crépuscule (hors exploitation) | 5 | 7 h 30 → 8 h 45 et 17 h → 18 h 30 : faible lumière |

- **Moments :** matin (9 h → 11 h), midi (11 h → 14 h), après-midi (14 h → 16 h 30), répartis à parts égales dans chaque niveau d'affluence. L'heure est tirée au hasard dans la plage, au pas de 5 min.
- **Une seule image par jour et par caméra :** deux images d'une même journée se ressemblent trop.
- **Vacances scolaires 2025-2026 :** jeu de données officiel du ministère (data.education.gouv.fr), consulté le 18/11/2026 ✅. Noël : 20/12 → 04/01, toutes zones. Hiver : A 07/02 → 22/02, B 14/02 → 01/03, C 21/02 → 08/03. Printemps : A 04/04 → 19/04, B 11/04 → 26/04, C 18/04 → 03/05.

**La collecte (à la main, dans le lecteur officiel, fiche 0021) :**
1. Pour chaque ligne du plan : ouvrir la caméra à la date indiquée et prendre l'image **la plus proche de l'heure cible**.
2. L'enregistrer dans `data/reference/images/` sous le nom `<slot_id>_<AAAAMMJJ>-<HHMM>.jpg`, avec l'heure réelle de l'image. Exemple : `ARC-04_20251227-1230.jpg`.
3. **Image absente** (caméra en panne, givrée, archive vide) : noter le créneau comme absent et prendre la **réserve suivante de la même caméra**.
4. Renseigner la **météo** dans le manifeste : `beau`, `couvert`, `neige-brouillard` ou `nuit`.
5. Lancer `python -m flowview.reference.manifest data/reference/sampling_plan.csv data/reference/images data/reference/manifest.csv`. Le script calcule les empreintes (SHA-256, empreinte de ressemblance), signale les noms non conformes et les **quasi-doublons**, puis affiche la couverture par strate.

**Règle anti-doublons :** deux images d'une même caméra dont les empreintes de ressemblance diffèrent de 10 bits ou moins sur 128 sont des quasi-doublons. La seconde est remplacée par une réserve. Les images de nuit sont exemptées, puisqu'elles se ressemblent par nature. Le seuil de 10 bits est à calibrer sur les premières images 🔎.

**Critère de passage :**
- les 150 créneaux sont couverts (réserves comprises) ;
- au moins 10 images par strate (caméra × affluence, moment, météo) ;
- aucun quasi-doublon ;
- `manifest.csv` est commité.

**À partir de ce commit, le jeu ne bouge plus.**

**L'image témoin du 14/02/2026 à 12 h 05** (choisie par Romuald) **n'entre pas** dans le jeu, puisqu'elle a été choisie à la main. Elle peut servir d'exemple dans le guide de comptage (étape 1.4).

**Note :** les créneaux « crépuscule » ont une plage horaire fixe. Fin décembre, 18 h est déjà la nuit. La strate se lira donc comme « hors exploitation, lumière faible ou nulle », et la météo réelle sera notée à la main.

### 2026-11-18 · Étape 1.2, plan révisé avant collecte
Romuald veut plus d'images, pré-annotées par un modèle et corrigées par lui (→ [0025](decisions/0025-pre-annotation-et-taille-du-jeu.md)), avec une collecte scriptée (→ [0024](decisions/0024-collecte-scriptee-adresses-du-lecteur.md)). Le plan est régénéré, même graine, **aucune image encore collectée** :
- **Référence : 3 × 80**. Par caméra : haute 22, moyenne 21, basse 21, nuit 8, crépuscule 8, plus 15 de réserve.
- **Contrôle : 3 × 10** sur Varet, Arpette et Aiguille Rouge (haute 4, moyenne 3, basse 3), plus 5 de réserve chacune. Il est rapporté à part et n'entre pas dans le critère de passage.
- **Critère de passage de 1.2 mis à jour :** les 240 créneaux de référence sont couverts, avec au moins 10 images par strate et aucun quasi-doublon.
- **Étape 1.4 :** pré-annotation par un modèle plus fort que la baseline, correction dans CVAT, et 24 images comptées d'abord à l'aveugle pour mesurer le biais d'ancrage (critère : écart moyen ≤ 1 personne).

### 2026-11-18 · Étape 1.2, collecte
- **Adresses :** Romuald a ouvert le 14/02/2026 dans le lecteur. Le lecteur charge un index du jour qui liste des images à adresse publique simple (fiche 0024, vérification).
- **Script :** `flowview/reference/collect.py`, avec 10 tests ; il ne demande que les créneaux du plan et attend 5 s entre deux requêtes.
- **Résolution :** les images d'archive font **18 543 × 3 953 px**, contre 600 px de haut en direct. Sur ARC-02 (14/12/2025, 10 h 10), des dizaines de skieurs sont nettement visibles autour de la gare.
- **Hypothèse :** la difficulté du comptage viendra moins de la taille des silhouettes que de leur nombre et de leur densité près des gares. Elle sera mesurée en 1.5.
- **Collecte complète lancée :** 270 créneaux, soit 240 de référence et 30 de contrôle.

### 2026-11-18 · Étapes 1.3 et 1.4 rédigées (en attente de validation)
- **1.3 :** proposition de seuil dans [evaluation.md](evaluation.md) (→ [0026](decisions/0026-seuil-d-acceptabilite.md), proposée). Cinq mesures sur `person` : erreur relative médiane ≤ 20 % ; MAE ≤ 1,5 pour moins de 5 personnes ; biais entre −10 et +10 % ; affluence haute ≤ 25 % ; au plus 0,5 fausse détection par image la nuit. **Aucun modèle ne tourne sur le jeu de référence avant que ce seuil soit validé et commité.**
- **1.4 :** guide de comptage dans [annotation.md](annotation.md) § 2 : qui compte, attributs `incertain` et `sur_remontee`, étiquette `inexploitable`, parcours par bandes, bords du 360°, ordre des séances. Tirage des 24 images à l'aveugle : `flowview.reference.blind` (graine 20261119, 8 par caméra, hors nuit), à lancer une fois le manifeste construit.

### 2026-11-18 · Étape 1.2, collecte terminée et manifeste construit
- **270 images collectées**, soit 240 de référence et 30 de contrôle. Pour 3 caméras sur 6, au moins une heure d'image s'écarte de la cible, au plus de 35 min.
- **5 créneaux sans image** (ARC-09, MTB-01, MTB-02, MTB-07, GRZ-10) : leur journée manque dans l'archive, par exemple le 29/12/2025 (index du jour vide ou erreur HTTP). Ils sont remplacés par les réserves suivantes de la même caméra : ARC-R01, MTB-R02, MTB-R03, MTB-R04 (MTB-R01 était vide aussi) et GRZ-R01.
- **Tailles réelles :** Arcabulle 18 543 × 3 953, Grizzly 12 000 × 2 441, Mont-Blanc 12 000 × 1 772 ; contrôle de 9 248 à 14 245 px de large. Environ 550 Mo, hors de Git.
- **Couverture de la référence :** au moins 21 images par caméra et par niveau d'affluence ; matin 65, midi 63, après-midi 65 ; nuit 24, crépuscule 23 ✅.
- **Calibration de la règle anti-doublons (prévue au protocole) :** avec le seuil provisoire de 10 bits, 13 paires étaient signalées. Elles étaient **toutes de jours différents**, à la même heure et par le même beau temps. Une caméra fixe garde la même structure d'image, et l'empreinte la retrouve d'un jour à l'autre. La paire la plus proche (GRZ-15 / GRZ-08, 3 bits) a été vérifiée à l'œil : skieurs et panneaux différents, donc pas un doublon. **Seuil fixé à 2 bits.** Il ne vise que le vrai cas à craindre : une caméra bloquée qui renvoie la même image plusieurs jours. Aucune empreinte SHA-256 identique, aucun quasi-doublon à 2 bits.
- **Météo :** à noter pendant l'annotation, par une étiquette d'image dans CVAT. Le critère « au moins 10 images par classe de météo » sera donc contrôlé à la fin de l'étape 1.4. Si une classe manque, on puise dans les réserves déjà tirées.
- **Critère de passage de 1.2 :** atteint pour la couverture et les doublons, avec la météo reportée en 1.4. **Le jeu est figé** : `data/reference/manifest.csv` est commité, avec les empreintes SHA-256.

### 2026-11-18 · Étapes 1.3 et 1.4 validées
- **Seuil S1 à S5** ([evaluation.md](evaluation.md), fiche 0026) et **guide de comptage** ([annotation.md](annotation.md)) **validés par Romuald**. Ils sont commités **avant tout lancement de modèle** sur le jeu de référence : ce commit sert de date de pré-enregistrement.
- **Critère de passage de 1.3 :** atteint.

### 2026-11-18 · Étape 1.4, séance A préparée
- **24 images tirées au sort** (`data/reference/blind_set.csv`, graine 20261119, 8 par caméra, hors nuit), copiées dans `data/reference/sessions/A_aveugle/`. Les dossiers de séance et d'annotations sont ajoutés au `.gitignore`.
- **Étiquettes CVAT :** `configs/cvat_labels.json`.
- **Mode d'emploi :** [annotation.md](annotation.md) § 3. **Aucun modèle n'a encore tourné sur le jeu de référence.**

### 2026-11-18 · Classes : 8 au lieu de `person` seule (avant tout modèle)
- **Constat de Romuald :** une seule classe ne suffit pas. Le sujet demande d'ailleurs 2 à 10 classes, et les scènes sont variées (télésièges, routes, villages, engins, tenues).
- **Décision** (→ [0027](decisions/0027-huit-classes-et-seuils-par-classe.md)) : skieur, snowboardeur, piéton, voiture, camion, bus, engin de neige, animal. Attributs `tenue`, `sur_remontee`, `incertain`, `type` (engins) ; étiquettes d'image `meteo`, `lieu`, `inexploitable`. Pas de classe d'âge ni de genre.
- **Seuils S6 et S7 ajoutés** ([evaluation.md](evaluation.md) § 3 bis). Ils sont validés et commités **avant tout lancement de modèle**, comme S1 à S5.
- **Séance A :** si le projet CVAT a été créé avec l'ancien label, remplacer son contenu par `configs/cvat_labels.json` avant d'annoter.

### 2026-11-18 · Séance A, tâche CVAT vérifiée
Projet « FlowView - référence » : 8 classes, attributs et 3 étiquettes d'image conformes à `configs/cvat_labels.json`. Tâche « A - sans aide (24) » : les 24 images de `blind_set.csv`, en pleine résolution (Arcabulle 18 543 × 3 953), qualité 100, un seul job, aucune annotation. Le comptage sans aide peut commencer.

### 2026-11-19 · Séance A : zones et points (avant tout modèle)
- **Constat :** 69 cadres pour la première image (ARC-03), soit 8 à 12 heures pour la séance au même rythme.
- **Décision** (→ [0028](decisions/0028-zones-de-comptage-et-points.md)) : on compte dans des **zones dessinées par Romuald** dans CVAT (Arcabulle 3 zones, Grizzly 2, Mont-Blanc 1, soit 39 à 58 % de l'image), par **points**. Arrivée et télésiège sont regroupés : sur un instantané, des sièges vides peuvent précéder des sièges pleins hors champ.
- **Alignement des panoramas :** décalage nul sur 64 images d'Arcabulle ; vérifié à l'œil sur Mont-Blanc et Grizzly. Les zones fixes sont donc valides toute la saison.
- **Outil :** `flowview.zones` (test d'appartenance à une zone, découpes à l'extérieur grisé), 15 tests au total.
- **ARC-03 recompté par zone :** 58 dans ARC-Z1, 9 dans ARC-Z3, 2 hors zone. 45 découpes prêtes pour les 23 autres images.
- **Pour plus tard, mode direct :** idée I-09, un chronomètre sur le cycle des livecams pour savoir quelle zone est filmée.

### 2026-11-19 · Séance A : Romuald annote lui-même, sans aide
Une pré-annotation de la séance A a été envisagée, puis abandonnée avant de tourner. **Romuald compte les 24 images lui-même, sans aide** : ARC-03 est déjà fait en cadres, et les 23 autres se font par points dans les zones (tâche « A - zones (points) », 45 découpes). Le protocole des fiches 0025 et 0028 est donc inchangé, et le biais d'ancrage sera bien mesuré. Le module `flowview.preannotate` (tuiles, classes selon le matériel, points aux pieds, 3 tests) est gardé pour la correction des 270 images, après la séance A.

### 2026-11-19 · Séance A : premier contrôle et zones à redessiner par piste
- **Pré-annotation** (YOLO26x par tuiles sur GPU, après correction des doublons au bord des tuiles) : 1 822 points sur les 45 découpes.
- **Contrôle sur les découpes comptées à la main :**
  - ARC-08 Z1 : 209 points proposés pour **241** comptés. Le modèle sous-compte la foule dense près de la gare.
  - ARC-08 Z2 : 92 proposés pour **21** comptés. L'écart vient d'une file de skieurs lointains sur la traversée : **ce sont de vraies personnes**, le modèle avait raison.
- **Règle précisée par Romuald :** toute personne dans la zone compte, même lointaine.
- **Zones à redessiner par piste** (décision de Romuald) : il y a plusieurs pistes et lieux différents dans une même zone actuelle. Les zones v1 sont gardées (`data/reference/sessions/zones_lesarcs_v1.json`, et dans l'historique Git).
- **Les 262 points comptés à la main sur ARC-08** sont mis à l'abri en coordonnées de l'image entière (`data/reference/sessions/hand_ARC-08_full_coords.json`), pour être rattachés aux nouvelles zones.

### 2026-12-03 · Séance A : zones v2 par piste
- **Zones redessinées par Romuald** (→ [0030](decisions/0030-zones-par-piste.md)) : 16 sur Arcabulle, 16 sur Grizzly (dont 4 ajoutées après coup), Mont-Blanc à peine retouché. Zones fines et complexes, pour mesurer jusqu'où le comptage peut être précis. Nommées et numérotées de gauche à droite, dans `configs/zones_lesarcs.json` (v2) et dans CVAT.
- **Chevauchements mesurés :** deux sont réels : la piste de luge tracée sur la piste devant la terrasse (57 % de la luge) et le téléski lointain de Grizzly recouvert par la piste devant le départ (55 %). Les autres sont des bords qui se touchent. Règle proposée : zones listées de la plus petite à la plus grande, la plus précise gagne.
- **Images de la séance :** une image entière par photo, grisée hors des zones (`data/reference/sessions/A_pistes/`, 24 images), au lieu de découpes. La zone de chaque point est calculée par le code. `flowview.zones` : 21 tests au total.
- **Pré-annotation v2** (YOLO26x, tuiles de 1280 px, confiance 0,20) : 2 039 points sur les 24 images.
  - Classes proposées : 1 278 piétons, 682 skieurs, 74 snowboardeurs, et 5 véhicules ou animaux.
  - Le modèle voit rarement les skis des silhouettes lointaines : la classe sera la correction la plus fréquente.
- **Tâche CVAT « A - pistes (points) »** (tâche 4) :
  - 2 118 points ; les comptes à la main sont marqués `manual` (331 : ARC-03, 69 cadres ramenés aux pieds ; ARC-08, 262 points), ceux du modèle `auto` (1 787) ;
  - les 23 étiquettes météo sont reprises de la tâche des découpes ;
  - sur ARC-03 et ARC-08, chaque point à la main absorbe au plus un point du modèle à moins de 80 px (appariement un pour un). Avec un seuil de 30 px, trop de doublons passaient : le point à la main et le point aux pieds du modèle ne tombent pas au même endroit de la silhouette.

### 2026-12-03 · Une seule classe pour les humains
- **Décision de Romuald** (→ [0031](decisions/0031-une-seule-classe-personne.md)) : `skieur`, `snowboardeur` et `pieton` deviennent `personne`. Corriger la classe de chaque silhouette coûtait trop, pour un chiffre qui ne décide de rien (le total décide).
- **Dans CVAT :** 1 317 points relabellisés `personne` dans les tâches 1, 3 et 4, sans perte (2 118 points dans la tâche 4 avant et après) ; étiquettes `snowboardeur` et `pieton` supprimées.
- **Seuils :** S6 supprimé, S1 à S5 et S7 inchangés. Le changement précède toute mesure de la baseline.

### 2026-12-03 · Première image corrigée (ARC-08)
- **Corrections de Romuald :** 52 points du modèle supprimés sur 192 (27 %), 11 personnes ajoutées.
- **Analyse des 52 suppressions :** 50 sont de **vraies personnes déjà pointées par Romuald**. Son point est sur le corps, celui du modèle aux pieds, entre 13 et 130 px plus bas. Ce sont donc des doublons : l'appariement à 80 px (agent) n'a pas suffi dans la foule. Seuls 2 points étaient de fausses détections.
- **Pourquoi le modèle « pointe les skis » :** le modèle détecte bien des personnes (classe COCO `person`). L'agent a placé le point en bas du cadre, au sol, pour décider de la zone, et sur un skieur ce point tombe sur les skis. Ce placement surprend à la correction et favorise les doublons.
- **Lecture :** sur cette image, le modèle se trompe peu (2 fausses détections, 11 oublis dans une foule de plus de 400 personnes). Le problème vient du placement du point, pas de la détection.- **Décision de Romuald** (→ [0032](decisions/0032-point-au-milieu-du-corps.md)) : le point se pose au milieu du corps. Le modèle est relancé en gardant le cadre, et la zone est décidée par les pieds. Les 22 images non corrigées et ARC-03 sont pré-annotées à nouveau, ARC-08 ne change pas.

### 2026-12-03 · 22 images corrigées par l'agent ; zones trop lointaines
- **Décision de Romuald** (→ [0033](decisions/0033-correction-de-la-seance-a-par-l-agent.md)) : l'agent corrige les 22 images restantes. Les zones où les personnes sont trop petites deviennent une limite du projet, et les zones seront redécoupées.
- **Résultat dans CVAT (tâche 4, vérifié) :**
  - 1 446 → 1 886 points sur les 22 images : 29 suppressions, 28 doutes, 469 ajouts (237 sûrs, 232 incertains), 74 doublons écartés ;
  - ARC-08 et ARC-33 inchangées ; tâche 4 : 2 516 points, tous `personne`, dont 260 incertains.
- **Rappel du modèle :** il trouve bien les personnes proches. Il en manque beaucoup dans les foules serrées, sur les télésièges et sur les pentes lointaines. ARC-53 a reçu 174 ajouts pour 384 points.
- **Fausses détections notables :** cabines, siège et poulie pris pour des véhicules, ombres de bosses, piquets, objets fixes qui reviennent au même pixel chaque jour sur Mont-Blanc.
- **Limite mesurée :** en dessous de 10 px de haut, on ne distingue plus une personne d'un piquet. 8 zones de Grizzly et 1 d'Arcabulle sont dans ce cas (tableau dans la fiche 0033). 266 silhouettes de 3 à 6 px n'ont pas été ajoutées.

### 2026-12-03 · Proposition de l'agent : zones v3, une zone = une décision (adoptée par Romuald → [0034](decisions/0034-zones-v3-une-zone-une-decision.md))
**Principes proposés :**
1. **Une zone répond à une question de l'exploitant** ([evaluation.md](evaluation.md) § 1) : faut-il ouvrir ou renforcer une remontée, envoyer du personnel au restaurant ou à l'accueil, prévenir les pisteurs ? Une zone qui ne sert à aucune décision n'est pas dessinée.
2. **Lisible :** la personne médiane y mesure au moins 15 px. Mesuré sur les 24 images : au-dessus de 15 px, moins de 10 % de doutes ; sous 10 px, 30 à 90 %.
3. **Bords sur des limites physiques** (barrière, filet, bord de piste damée, mur), jamais au milieu d'une foule. La zone reste décidée aux pieds, donc une personne n'est jamais comptée deux fois. L'image de correction est grisée avec une marge, pour voir la personne en entier.
4. **Assez de monde pour mesurer :** des personnes sur au moins la moitié des images.
5. **3 ou 4 zones par caméra**, pas 16.

**Découpage proposé :**

| Caméra | Zone v3 | Reprend (v2) | Décision servie |
|---|---|---|---|
| Arcabulle | A1 Plateau du sommet : sortie du Transarc, chalets | Z02 | accueil et personnel au sommet |
| Arcabulle | A2 Télésiège Arcabulle : arrivée et ligne | Z07 | charge du télésiège |
| Arcabulle | A3 Pistes proches (luge, devant la terrasse, sous la ligne) | Z05, Z06, Z13 | prévenir les pisteurs |
| Arcabulle | A4 Pistes moyennes, en tendance seulement | Z04, Z15 (12 à 16 px) | tendance, sans chiffre précis |
| Grizzly | G1 Télésiège Grizzly : abords de la gare et sièges | Z02 à droite de la gare + Z07 | ouvrir ou renforcer la remontée ; file qui ne se résorbe pas (I-03) |
| Grizzly | G2 Front de neige, espace luge, piste devant la gare | Z02 à gauche de la gare + partie proche de Z15 | accueil, école de ski |
| Grizzly | G3 Pente au-dessus de la gare | Z12 | skieurs qui arrivent vers la gare |
| Mont-Blanc | M1 Replat devant la gare : sortie du télésiège, groupes | Z1, entre la barrière et la gare, sous la rupture de pente | sécurité et fluidité à la sortie |
| Mont-Blanc | M2 Pistes : descente le long des filets et pente au-dessus | reste de Z1 | prévenir les pisteurs |

**Révision du 03/12 après tracé sur les images** (`scratchpad/v3/v3_*.jpg`, hors Git) :
- **Arcabulle :** la terrasse n'est pas identifiable sur l'image ; le plateau est surtout la sortie du Transarc. A1 reprend donc tout Z02 au lieu d'un découpage terrasse / arrivée. A1 concentre 62 % des personnes d'Arcabulle.
- **Grizzly :** la foule qui attend le télésiège est à droite de la gare, dans Z02 et non dans Z07. G1 prend cette partie ; la gare elle-même n'est dans aucune zone.
- **Mont-Blanc :** la ligne descend vers la vallée depuis la gare : c'est une **arrivée** (confirmé par Romuald le 03/12). Pas de file visible : M1 devient le replat de sortie, coupé à la barrière (côté gauche) et à la rupture de pente (en haut).

- **Abandonnées :** les zones lointaines ou vides (Arcabulle Z03, Z08 à Z12, Z14, Z16 ; Grizzly Z03 à Z06, Z08 à Z11, Z13, Z14, Z16, partie lointaine de Z15). Elles sont gardées dans la v2 pour l'historique et citées comme limite.
- **Coût d'annotation nul si les zones v3 restent à l'intérieur des zones v2 :** la correction porte sur l'image entière et la zone est calculée par le code. Il suffit de redessiner, sans recorriger.
- **La règle du 19/11 reste vraie :** toute personne dans une zone compte, même lointaine. Mais une zone n'est plus dessinée là où l'on ne peut pas voir les personnes.

### 2026-12-14 · Zones v3 en place
- **Dans CVAT :** 12 polygones pré-tracés par l'agent (étiquette `zone_v3`), enregistrés par Romuald sans retouche.
- **Configuration :** `configs/zones_lesarcs.json` version 3 : 9 zones, chacune avec sa décision ; 23 tests passent.
- **Séance A recomptée** (tableau dans la fiche [0034](decisions/0034-zones-v3-une-zone-une-decision.md)) : toutes les zones v3 sont lisibles (personne médiane ≥ 15 px) ; 15 % des points tombent hors v3, dans les zones lointaines abandonnées. GRZ-G3 a 33 % de points incertains, à surveiller.
- **Suite :** pré-annoter les 270 images en ne gardant que les zones v3, puis corriger.

### 2026-12-14 · Séance B lancée
- **216 images** (240 de référence moins les 24 de la séance A), grisées hors zones v3 (`data/reference/sessions/B_reference/`), pré-annotées par YOLO26x en tuiles.
- **10 images comptées deux fois** (→ [0035](decisions/0035-double-comptage-10-images.md)) : tirage stratifié par caméra et affluence, de jour, graine 20261214 (`data/reference/double_count.csv`). Romuald les compte à l'aveugle, dans une tâche CVAT sans points.
- **Pré-annotation terminée :** 14 345 personnes proposées sur 216 images (plus 20 véhicules ou animaux), dont 2 856 à confiance < 0,4. Par zone : A1 7 373, A2 830, A3 1 130, A4 1 519, G1 470, G2 309, G3 75, M1 1 252, M2 1 338. Hauteur médiane ≥ 17 px dans toutes les zones ; A4 et G3 ont 11 à 13 % de personnes sous 10 px. Les images de nuit sont presque vides (0 à 2 personnes), comme attendu.


### 2026-12-14 · Séance B corrigée
- **216 images corrigées par l'agent** (→ [0036](decisions/0036-correction-de-la-seance-b-par-l-agent.md)) : 15 664 points, dont 15 657 personnes (1 076 `incertain`) et 7 chiens.
- **La 2e passe compte :** tuiles de 640 px agrandies à 1 280, confiance 0,10. Elle a trouvé 841 personnes sûres que la 1re passe ratait, surtout dans les foules d'A1 et en A4.
- **Sous-comptage résiduel estimé :** environ 220 personnes sûres parmi les candidats faibles non ajoutés à Arcabulle. Le double comptage de Romuald (10 images, tâche CVAT 5) mesurera le reste.
- **Zones à trancher :** G3 a 52 % d'incertains ; A4 en a 24 %, juste sous le seuil d'un quart.
- **Contrôle à la place du comptage à l'aveugle** (→ [0037](decisions/0037-controle-des-points-au-lieu-du-comptage-a-l-aveugle.md)) : Romuald contrôle les points de l'agent sur les 10 images tirées au sort (tâche CVAT 6). L'écart mesuré sera un minimum, à cause du biais d'ancrage.

### 2026-12-14 · Étapes 1.5 à 1.7 : la baseline
- **Vérité terrain :** `data/reference/ground_truth.csv` (versionné), 240 images, 17 731 personnes dans les zones v3, dont 1 194 `incertain` (comptées comme des personnes). Une ligne par image et par zone.
- **Notebook :** `notebooks/01_baseline.ipynb` (`scripts/make_baseline_notebook.py` le régénère). Modèle `yolo26n.pt` (COCO), seuil de confiance 0,25 fixé avant les résultats. Une détection compte dans la zone de ses pieds.
- **Défaut trouvé en route** (→ [0039](decisions/0039-zones-en-plusieurs-morceaux-grisees-par-erreur.md)) : des morceaux de zones étaient grisés pendant l'annotation de la séance B. La comparaison se fait sur ce qui a été annoté.

**Résultat face au seuil** (162 images de jour avec au moins 5 personnes, 31 avec moins, 47 de nuit) :

| Configuration | S1 ≤ 20 % | S2 ≤ 1,5 | S3 entre ±10 % | S4 ≤ 25 % | S5 ≤ 0,5 |
|---|---|---|---|---|---|
| Image entière, 640 px (la baseline du plan) | 100 % ❌ | 0,97 ✅ | −96 % ❌ | 100 % ❌ | 0,17 ✅ |
| Image entière, 1 280 px | 87 % ❌ | 0,94 ✅ | −82 % ❌ | 90 % ❌ | 0,57 ❌ |
| **Tuiles de 1 280 px** | **18,7 % ✅** | **1,19 ✅** | **−15,6 % ❌** | **21,6 % ✅** | **1,06 ❌** |

- **Baseline du plan :** échec net. Un panorama de 12 000 à 18 500 px réduit à 640 px laisse des personnes de quelques pixels : le modèle en rate 96 %.
- **Par tuiles :** 3 seuils sur 5 sont tenus. Il reste un sous-comptage systématique (S3 : −16 %) et environ 1 fausse détection par image de nuit (S5).
- **Balayage du seuil de confiance (indicatif) :** à 0,15, S1, S3 et S4 passent (10 %, +3 %, 11 %), mais S2 (3,5) et S5 (2,3) s'effondrent. Choisir ce seuil sur le jeu de référence serait optimiste, donc on garde 0,25.

**Étape 1.6 · Analyse des erreurs.** La cause dominante est **la taille**.
- **Rappel par hauteur de personne,** en tuiles : 11 % sous 10 px, 49 % de 10 à 20 px, 61 % de 20 à 40 px, 83 % de 40 à 80 px, 97 % au-delà.
- **Corrélation de rang** entre l'erreur et la hauteur médiane des personnes d'une image : −0,49.
- **Le sous-comptage suit les zones lointaines.** Rapport compté / vrai : A2 0,51, A3 0,58, A4 0,64, M2 0,73, A1 0,81 ; à l'inverse, M1 0,91, G1 0,94 et G2 1,00. Biais médian : de −23 à −30 % à Arcabulle, de −13 à −22 % à Mont-Blanc, environ 0 à Grizzly.
- **Les 10 pires images en erreur relative** sont surtout des images à 5 ou 13 personnes, où quelques personnes de plus ou de moins pèsent lourd. S'y ajoutent ARC-53 (499 vraies, 271 comptées) et MTB-46 (60 vraies, 32 comptées), deux foules lointaines.
- **Seconde cause :** les fausses détections de nuit (S5).
- **Pistes pour la suite :**
  - une deuxième passe sur des tuiles plus petites et agrandies (comme la 2e passe de la séance B, qui a trouvé 841 personnes de plus), ou un modèle plus grand par tuiles ;
  - la nuit, un seuil plus haut ou aucune mesure hors exploitation.

**Étape 1.7 · Reproductibilité.**
- Les détections relancées de zéro sur 12 images tirées au hasard sont **identiques** au cache (12/12).
- Le notebook se réexécute entièrement depuis le cache (`nbconvert --execute`).
- Sans les images (hors Git, droits), un clone vierge ne peut pas relancer le modèle. Le manifeste donne leur source et leur empreinte.

**Limites à dire dans le rapport :**
- **Circularité :** la vérité terrain vient de YOLO26x par tuiles, corrigé par l'agent. Elle peut favoriser un modèle de la même famille. Le contrôle de 10 images par Romuald (fiche 0037) le mesure en partie.
- **Seuils limites :** S1 et S2 passent de peu (18,7 % pour 20 % ; 1,19 pour 1,5).

### 2026-12-15 · Étape 1.8 : S3 corrigé, S5 mesuré en excès (→ [0041](decisions/0041-tuiles-agrandies-et-seuils-par-camera.md))
- **Méthode :** les seuils sont réglés sur une moitié des images et jugés sur l'autre moitié, jamais vue par le réglage.
- **Détection :** tuiles de 640 px agrandies deux fois, et seulement là où il y a une zone. Le coût est de 5,4 s par image à Arcabulle, contre 3,9 s avant.
- **Seuils :** un seuil par caméra le jour (Arcabulle 0,15, Grizzly 0,35, Mont-Blanc 0,20) et 0,35 hors des heures d'exploitation.
- **Moitié test :** S1 10,1 % ✅, S2 1,36 ✅, S3 +0,3 % ✅, S4 13,5 % ✅.
- **S5 :** l'ancien S5 échouait (1,96), parce que le crépuscule contient de vrais skieurs. **Romuald a décidé** de mesurer S5 en excès sur le nombre vrai : 0,30 ✅. Les cinq seuils passent sur la moitié test.
- **Pré-enregistrement :** ce changement de formule vient après les résultats. Il est daté et motivé dans la fiche 0041, et l'ancienne mesure reste affichée.
- **Causes trouvées :** le sous-comptage venait des skieurs lointains ; les faux positifs de Grizzly sont de petits conifères isolés sur la neige.
- **Service :** il applique ces réglages (`configs/detector.json`) et compte exactement comme l'évaluation.

### 2026-12-15 · Zones v3 gardées, marge et statut mesuré (→ [0042](decisions/0042-zones-v3-marge-et-statut-mesure.md))
- **Romuald** écarte les zones v4 et garde ses zones v3 dessinées à la main, avec une marge d'une personne pour ceux qui débordent de la piste.
- **Statut mesuré par zone :** 7 comptées, A2 en tendance (−23 %), G3 retirée (21 % des skieurs retrouvés, +84 % de biais). G3 n'entre plus dans le total du service ni dans l'évaluation.
- **Marge vérifiée :** +7,5 % à Arcabulle, +23 % à Grizzly, +6,6 % à Mont-Blanc, très majoritairement de vraies personnes.
- **Seuil de Grizzly :** sans G3, la règle de réglage choisit 0,25. **Romuald l'adopte.** G1 et G2 passent à 8 % d'erreur médiane.
- **Moitié test, nouveau réglage :** S1 8,1 %, S2 1,13, S3 +0,8 %, S4 9,4 %, S5 0,22. Les cinq seuils tiennent. S2 de Grizzly (1,4) est à surveiller.

### 2026-12-15 · Étape 1.9 : statistiques du comptage (→ [0043](decisions/0043-statistiques-du-comptage.md))
- **Notebook `02_statistiques` :** compté contre vrai, Bland-Altman, intervalles par bootstrap sur S1 à S5, Wilcoxon apparié, statistiques par zone, matrice zone vraie × zone attribuée, précision, rappel et F1, courbe précision-rappel, cartes des erreurs, robustesse.
- **Incertitude :** les cinq seuils tiennent. S2 seul n'est pas assuré à 95 % (intervalle jusqu'à 1,87, sur 15 images).
- **Accord :** Spearman 0,995, R² sur y = x 0,98. Une image isolée peut se tromper de ±30 % (limites de Bland-Altman).
- **Gain de l'étape 1.8 démontré :** l'erreur médiane passe de 16,7 % à 8,1 %, avec p = 4·10⁻⁵.
- **Erreurs :** ce sont des oublis de petites personnes (rappel de 43 % sous 10 px) et des fausses détections fixes, pas des erreurs de zone (3 sur 6 228).

### 2026-12-15 · Étape 1.10 : comparaison des modèles (→ [0044](decisions/0044-comparaison-des-modeles.md))
- **Notebook `03_comparaison_modeles` :** 7 configurations, mêmes règles de réglage, jugées sur la moitié test ; comptage (S1 à S5 avec intervalles), détection (précision, rappel, AP50, AP50-95), coût (temps sur carte graphique et sur processeur), un run MLflow par configuration.
- **YOLO26s et YOLO26m comptent mieux** que YOLO26n (S2 0,67 et 0,40 contre 1,13 ; S4 5,2 % et 3,1 % contre 9,4 %). **RT-DETR-l compte moins bien.**
- **Sur processeur, un cycle des 3 caméras** prend 54 s avec n, 142 s avec s, 377 s avec m, pour 300 s disponibles (`notes_cpu.md`).
- **Un bon mAP ne garantit pas un bon comptage :** même AP50 pour deux configurations, erreur de compte 1,7 fois plus grande pour l'une.
- **Choix du modèle du service :** YOLO26s, décidé par Romuald (→ [0045](decisions/0045-service-sur-yolo26s.md)). Le statut des zones a été remesuré : A3 passe en tendance (biais −18 %).

