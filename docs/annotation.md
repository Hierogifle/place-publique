# Annotation — outil et méthode

*Outil choisi : **CVAT** (fiche [0025](decisions/0025-pre-annotation-et-taille-du-jeu.md)). Il sert aux images maintenant (vérité terrain du palier 1) et à la vidéo plus tard (pistes de suivi).*

## 1. Installation locale (faite le 18/11/2026)
- **Version :** CVAT **v2.83.0** (sortie le 12/11/2026), licence MIT. Dépôt cloné **hors du projet**, dans `M2/cvat/` : il ne fait pas partie de notre code.
- **Lancement :** Docker Compose. Toutes les images sont officielles : `cvat/server`, `cvat/ui`, `postgres`, `redis`, `traefik`, `clickhouse`, `grafana`, `vector`, `opa`, `kvrocks`.
- **Adresse :** <http://localhost:8080>, en local seulement.

Commandes (depuis le dossier `M2/cvat`) :
```bash
docker compose up -d      # démarrer
docker compose stop       # arrêter (les annotations sont conservées)
docker compose down       # supprimer les conteneurs (les volumes de données restent)
```

**Compte :** Romuald a créé son compte depuis l'interface web le 18/11/2026. C'est un compte utilisateur, suffisant pour annoter. L'agent ne choisit jamais de mot de passe. Si un compte administrateur devient nécessaire, Romuald le crée avec cette commande, dans un terminal :
```bash
docker exec -it cvat_server bash -ic "python3 ~/manage.py createsuperuser"
```

**Docker Desktop, incident du 18/11 :** une erreur « Inference manager » est apparue au démarrage. Elle venait de deux instances de Docker Desktop lancées en même temps ; le moteur est resté actif. Si elle revient, désactiver « Docker Model Runner » dans les réglages de Docker Desktop. Ce module ne sert pas au projet.

## 2. Guide de comptage (étape 1.4) — à lire avant la première image

> Validé par Romuald le 18/11/2026. Ces règles s'appliquent **à l'identique** au comptage sans aide et à la correction après pré-annotation.

### 2.1 Les classes et leurs attributs
*Mise à jour du 03/12/2026 (fiche [0031](decisions/0031-une-seule-classe-personne.md)) : **une seule classe pour les humains, `personne`**. Les tableaux `skieur` / `snowboardeur` / `pieton` et l'attribut `tenue` ci-dessous ne s'appliquent plus.*

*Mise à jour du 18/11/2026 (fiche [0027](decisions/0027-huit-classes-et-seuils-par-classe.md)) : 8 classes au lieu de `person` seule. Étiquettes à coller dans CVAT : `configs/cvat_labels.json`.*

**Personnes : la classe dit ce que fait la personne, pas ce qu'elle porte.**
| Classe | Quand | Exemples |
|---|---|---|
| `skieur` | Skis **aux pieds** | Skieur sur la piste, à l'arrêt skis aux pieds, assis sur un télésiège avec ses skis |
| `snowboardeur` | Snowboard **aux pieds** (ou attaché à un pied) | Snowboardeur sur la piste, sur le télésiège |
| `pieton` | **À pied**, sans matériel de glisse aux pieds | Marche en chaussures de ski, skis portés à la main, raquettes, tenue de ville en terrasse ou au village |

| Attribut (personnes) | Valeur | Quand le changer |
|---|---|---|
| `tenue` | `ski` par défaut / `ville` | Mettre `ville` pour une tenue de ville : manteau, jean, pas de combinaison |
| `sur_remontee` | coché / non | La personne est sur un siège, dans une cabine ou sur un téléski |
| `incertain` | coché / non | Doute sur la présence (poteau, ombre, silhouette très lointaine) **ou** sur la classe. Pour du matériel de glisse dont on ne sait pas si ce sont des skis ou un snowboard : `skieur` + `incertain` |

**Véhicules, engins et animaux**
| Classe | Quand | Attribut |
|---|---|---|
| `voiture` | Voiture de tourisme | `incertain` |
| `camion` | Utilitaire, camionnette, camion | `incertain` |
| `bus` | Navette, car, bus | `incertain` |
| `engin_neige` | Dameuse, motoneige, quad | `type` (dameuse, motoneige, quad, autre) et `incertain`. **Son conducteur visible est annoté en plus**, comme `personne` |
| `animal` | Chien surtout | `incertain` |

**Ce qu'on n'annote jamais :** reflets dans une vitre, affiches, statues, mannequins, ombres. Pas d'âge, pas de genre, aucune caractéristique de la personne au-delà de son activité et de sa tenue.

**Étiquettes d'image (une par image) :**
- `meteo` : beau, couvert, neige-brouillard ou nuit ;
- `lieu` : piste, gare-remontee, front-de-neige-terrasse ou route-village. Si plusieurs lieux sont visibles, on prend celui qui occupe le plus l'image ;
- `inexploitable` : objectif givré ou couvert, image noire ou corrompue. Dans ce cas, aucun cadre.

### 2.2 Comment parcourir une image
1. **Zoom à 100 %** ; les panoramas font environ 18 500 × 4 000 px.
2. **Balayer de gauche à droite, par bandes**, sans sauter de zone : terrasses, files, gares, pistes, et le ciel (télésièges).
3. **Bords du panorama 360° :** le bord gauche et le bord droit montrent le même endroit. Une personne coupée en deux n'est comptée **qu'une fois, sur le bord gauche**.
4. **Image inexploitable** : étiquette `inexploitable`, aucun cadre. Elle sera comptée comme « pas de donnée », jamais comme zéro.
5. **Étiquettes d'image :** `meteo` et `lieu` sur chaque image. La météo est reportée ensuite dans la colonne `weather` du manifeste.

### 2.3 Ordre des séances (pour mesurer le biais d'ancrage, fiche 0025)
1. **Séance A, sans aide :** les **24 images tirées au sort** (8 par caméra, `data/reference/blind_set.csv`), dans une tâche CVAT **sans aucun cadre pré-calculé**.
2. **Au moins un jour plus tard :** les 240 images de référence et les 30 de contrôle, avec la pré-annotation d'un modèle **plus fort que la baseline**, dans une autre tâche. On supprime les faux cadres, on ajuste, puis on balaie pour ajouter les oubliés.
3. **Comparaison automatique** des 24 images : comptage sans aide contre comptage corrigé. Critère : écart moyen ≤ 1 personne (voir [evaluation.md](evaluation.md) § 4).

### 2.4 Exports
- **CVAT :** export au format COCO, dans `data/reference/annotations/` (hors de Git, comme les images).
- **Versionné :** `data/reference/ground_truth.csv`. Par image : le nombre d'objets certains et incertains **par classe**, les personnes sur une remontée, la répartition des tenues, la météo, le lieu et l'étiquette inexploitable.

### 2.5 Exemple
L'image témoin du 14/02/2026 à 12 h 05 (hors jeu de référence, fiche 0023) sert d'exemple pour se faire la main avant la séance A. Elle n'entre dans aucune mesure.

## 3. Séance A, sans aide : mode d'emploi
**Images :** les 24 de `data/reference/blind_set.csv` (graine 20261119, 8 par caméra, hors nuit), copiées dans `data/reference/sessions/A_aveugle/` (hors de Git).

**Dans CVAT** (<http://localhost:8080>) :
1. **Projets → +** : nom `FlowView — référence`. Dans « Constructeur », onglet **Raw**, coller le contenu de `configs/cvat_labels.json`, puis valider. On obtient les 8 classes (§ 2.1) avec leurs attributs, et les étiquettes d'image `meteo`, `lieu` et `inexploitable`. **Si le projet existe déjà avec l'ancien label `person` et sans annotation, remplacer le contenu Raw par le nouveau.**
2. **Tâches → +** : nom `A — sans aide (24)`, projet `FlowView — référence`. Ajouter les 24 fichiers du dossier `A_aveugle`.
3. **Configuration avancée :** **Qualité d'image : 100**, pour voir les silhouettes lointaines sans compression. Laisser les autres réglages par défaut.
4. **Annoter** en suivant le guide (§ 2) : zoom à 100 %, bandes de gauche à droite, une étiquette `meteo` par image.
5. **Aucune pré-annotation** dans cette tâche. Ne pas ouvrir la tâche pré-annotée sur ces images avant le lendemain.
6. **Noter le temps passé** par image (approximatif). Il servira à estimer la durée des séances suivantes.
7. **À la fin :** Actions → Exporter les annotations → **COCO 1.0**, dans `data/reference/annotations/A_aveugle/`.

## 4. Séance A révisée : zones et points (19/11/2026)
*Fiche [0028](decisions/0028-zones-de-comptage-et-points.md).*

**Pourquoi :** la première image a demandé 69 cadres. Au même rythme, la séance prendrait 8 à 12 heures.

**Ce qui change :**
- **On ne compte que dans les zones** dessinées par Romuald (`configs/zones_lesarcs.json`).
- **Un point par objet** au lieu d'un cadre : outil **Points** dans CVAT. Le point se place **aux pieds** de la personne (ou au bas de l'objet). Mêmes classes et mêmes attributs qu'avant.
- **Images :** des découpes par zone, avec l'extérieur grisé, dans `data/reference/sessions/A_zones/` : 45 découpes pour les 23 images restantes. ARC-03 est déjà fait : ses 69 cadres sont recomptés par zone (58 dans ARC-Z1, 9 dans ARC-Z3, 2 hors zone).
- **Étiquettes d'image :** `meteo` et `lieu` sur chaque découpe ; `inexploitable` si besoin.

**Dans CVAT :** projet `FlowView - référence` → nouvelle tâche `A - zones (points)`, avec les 45 découpes, **qualité 100**. On n'ajoute plus rien à la tâche « A - sans aide (24) », qui garde ARC-03.

**Règle précisée le 19/11/2026 (Romuald) :** **toute personne dans la zone compte, même lointaine et minuscule.** Exemple : la file de skieurs sur la traversée en haut d'ARC-08 Z2, que le modèle a trouvée et que le comptage à la main avait laissée de côté. Pendant la correction, on balaie aussi l'horizon de la zone.

## 5. Zones v2 par piste (03/12/2026)
*Fiche [0030](decisions/0030-zones-par-piste.md).*

- **33 zones** (`configs/zones_lesarcs.json`, version 2), dessinées par Romuald et nommées dans l'attribut `nom` de la tâche CVAT « Zones ».
- **On corrige une image entière par photo**, grisée hors des zones (`data/reference/sessions/A_pistes/`). On ne choisit pas la zone d'un point : le code la calcule à partir de sa position (point aux pieds).
- **Un point dans deux zones** va à la plus petite (exemple : un lugeur sur la piste de luge, tracée sur une piste de ski).
- La règle du 19/11 reste valable : **toute personne dans une zone compte, même lointaine.**
- **Où poser le point (03/12/2026, fiche [0032](decisions/0032-point-au-milieu-du-corps.md)) : au milieu du corps** de la personne, comme les points proposés par le modèle. La zone est calculée à partir des pieds, par le code.

## 6. Correction par l'agent et limite de taille (03/12/2026)
*Fiche [0033](decisions/0033-correction-de-la-seance-a-par-l-agent.md).*

- Les 22 images restantes de la séance A ont été corrigées par l'agent ; ARC-08 et ARC-33 l'ont été par Romuald.
- **Une personne de moins de 10 px de haut est marquée `incertain`.** En dessous, on ne la distingue plus d'un piquet ou d'un arbuste.
- **Seuil proposé pour une zone analysable :** personne médiane d'au moins 15 px. Les zones plus lointaines sont une limite du projet, à redécouper (proposition dans [palier-1.md](palier-1.md)).

## 7. Zones v3 dans CVAT (03/12/2026, pré-tracées le 14/12/2026)
*Fiche [0034](decisions/0034-zones-v3-une-zone-une-decision.md).*

**Ce que l'agent a fait :** les 12 polygones v3 sont pré-tracés dans la tâche **« Zones »** (projet « FlowView - zones »), sous une étiquette à part, **`zone_v3`**. Ils sont calculés à partir des zones v2 (union, découpe à la gare ou à la barrière), donc ils restent à l'intérieur des zones v2. L'attribut `nom` suit la convention v2 : `ARC-A1 Plateau du sommet…`, `GRZ-G1 …`, `MTB-M1 …`. Les zones v2 (étiquette `zone`) ne sont pas touchées.

**Ce que Romuald fait :**
1. Ouvrir la tâche « Zones ». Dans l'onglet **Labels** du panneau de droite, masquer `zone` (icône œil) pour ne voir que `zone_v3`.
2. **Ajuster les bords** si besoin, sans sortir des zones v2 : la séance A n'a été corrigée que là.
3. **Suivre les limites physiques** : barrière, gare, bord de piste, rupture de pente. Ne pas couper un groupe de personnes.
4. **Zone en plusieurs morceaux** (A4, G1, G2) : un polygone par morceau, avec le même `nom`.
5. **Enregistrer** (Ctrl+S). L'agent exporte ensuite `zone_v3` dans `configs/zones_lesarcs.json` (version 3).

*Fait le 14/12/2026 : zones enregistrées sans retouche et exportées en version 3.*

## 8. Comptage à l'aveugle des 10 images (14/12/2026)
*Fiche [0035](decisions/0035-double-comptage-10-images.md).*

- **Tâche CVAT :** « B - comptage à l'aveugle (10) », projet « FlowView - référence », 10 images grisées hors zones v3, **aucun point**.
- **Règles :** celles du § 2 et du § 5 : un point au milieu du corps, toute personne dans une zone compte, même lointaine ; `incertain` en cas de doute.
- **Ne pas ouvrir** la pré-annotation de ces 10 images avant d'avoir fini. L'agent ne regarde pas ce comptage avant d'avoir corrigé les siennes.
- **Noter le temps passé** par image.
