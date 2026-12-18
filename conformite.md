# Conformité : RGPD, AI Act, protection dès la conception, licences

*Version 1.1 · 2026-12-16 · fiches [0046](docs/decisions/0046-images-de-la-journee-sans-flou.md) et [0049](docs/decisions/0049-suivi-des-personnes-sur-video.md) (mode direct). Les textes de loi et la position de la CNIL viennent de la veille (Q7 et Q8, sources relues le 2026-11-17). ✅ = vérifié, avec la source ; 🔎 = supposé, à confirmer.*

Ce document dit ce que FlowView fait des images, sur quelle base, et ce qui reste à régler avant un vrai déploiement. Il distingue deux situations :

- **Le produit** que FlowView vendrait à une station : c'est elle qui possède les caméras.
- **Le projet d'école** : nous utilisons les webcams publiques des Arcs sans accord de la station (fiche 0021).

## 1. En bref

| Question | Réponse |
|---|---|
| Qui est responsable du traitement ? | **La station**, propriétaire des caméras et seule à traiter ses images. FlowView est son **sous-traitant** (RGPD, art. 28). C'est le principe posé par Romuald (fiche 0046). |
| Données personnelles ? | **Oui.** Des personnes peuvent être reconnaissables sur les images analysées. Elles sont gardées 24 heures, sans flou. |
| Base légale | **Intérêt légitime de la station** (art. 6.1.f) : gérer l'affluence et les files. |
| Conservation | Images analysées : **24 heures**, puis effacées automatiquement. Décomptes : gardés. Aucune image en pleine résolution n'est enregistrée. |
| AI Act | **Risque minimal** : ni biométrie, ni identification, ni action sur les remontées. Le mode direct suit une personne le temps qu'elle traverse l'image, sans la reconnaître. FlowView informe, l'humain décide. |
| Écart avec l'énoncé | Oui : l'énoncé demande « aucune image stockée ». FlowView garde les images de la journée, sans flou. L'écart est voulu et justifié au § 4. |
| Licence du modèle | Ultralytics YOLO est sous **AGPL-3.0** ✅. Pour un produit fermé, il faudrait une licence commerciale ou un modèle sous licence permissive (§ 7). |

## 2. Ce que FlowView traite

| Donnée | Où | Combien de temps | Qui la voit |
|---|---|---|---|
| Image téléchargée de la webcam (pleine résolution, jusqu'à 18 543 × 3 953 px à Arcabulle) | En mémoire, le temps de l'analyse | Quelques secondes : **jamais écrite sur disque** | Personne |
| Image analysée : réduite à **2 400 px de large**, cadres sur les objets comptés, **sans flou** | `data/app/media/` (volume Docker `/data`) | **24 heures**, puis effacée (fiche 0046) | Les utilisateurs du tableau de bord |
| Image envoyée à l'API `/api/infer` | Même dossier | 24 heures, même règle | Celui qui l'a envoyée |
| Décomptes : total, par classe, par zone, heure de la prise de vue | Base SQLite | Pas de limite aujourd'hui | Tableau de bord |
| Mode direct (fiche 0049) : images de la vidéo, cadres et numéros de suivi | En mémoire, le temps de l'analyse ; le numéro, tant que la personne est dans le champ | **Jamais écrits sur disque** | Les utilisateurs de la page « En direct », 3 à la fois au plus |
| Mode direct : passages et personnes dans l'image, par minute | Base SQLite (`live_minutes`) | Pas de limite aujourd'hui | Page « En direct » |
| Adresse, nom et emplacement de chaque caméra | Base SQLite | Tant que la caméra existe | Tableau de bord |

- **Aucune donnée gardée sur une personne en particulier :** pas d'identifiant gardé, pas de visage, pas d'âge ni de genre.
- **Le mode direct suit, il n'identifie pas** (fiche 0049). Sur une vidéo, une personne reçoit un numéro tant qu'elle est dans le champ, pour savoir si elle franchit la ligne de comptage. Ce numéro vit en mémoire et disparaît avec elle. Rien ne permet de reconnaître une personne qui revient : ni visage, ni apparence, ni trajectoire gardée. Seuls les totaux par minute sont écrits.
- **Volume :** 3 caméras toutes les 5 minutes font 864 images par jour. Une image pèse 170 à 220 Ko (mesuré), soit environ 165 Mo gardés au plus.
- **Ce qu'on voit d'une personne sur l'image gardée** (mesuré sur la séance B, YOLO26s) :

  | Caméra | Réduction | Hauteur d'une personne affichée : médiane | 95 % sont plus petites que | Maximum |
  |---|---:|---:|---:|---:|
  | Arcabulle | ÷ 7,7 | 7 px | 18 px | 49 px |
  | Grizzly | ÷ 5,0 | 24 px | 33 px | 43 px |
  | Mont-Blanc | ÷ 5,0 | 13 px | 57 px | 77 px |

  La plupart des personnes font quelques pixels de haut : une silhouette, pas un visage. Les plus proches, à Mont-Blanc, peuvent rester reconnaissables par leur tenue ou leur allure. C'est pourquoi ces images restent des données personnelles.

## 3. RGPD

| Obligation (règlement 2016/679) | Ce que fait FlowView | État |
|---|---|---|
| **Responsable et sous-traitant** (art. 4, 28) | La station décide de la finalité et des caméras ; FlowView traite pour son compte | Contrat de sous-traitance **à signer** avant un déploiement |
| **Base légale** (art. 6.1.f) | Intérêt légitime : gestion des flux, sécurité des files, information des clients | Mise en balance **à écrire** avec la station |
| **Minimisation** (art. 5.1.c) | Image réduite à 2 400 px ; pleine résolution jamais écrite ; pas d'attribut sur les personnes ; seuls les décomptes sont gardés au-delà d'une journée | ✅ dans le code |
| **Limitation de la conservation** (art. 5.1.e) | Images effacées après 24 h (`purge_images`, à chaque mesure et au démarrage) | ✅ dans le code et testé |
| **Protection dès la conception** (art. 25) | Voir § 6 | En partie : pas de flou (décision de Romuald) |
| **Sécurité** (art. 32) | Service ouvert sur 127.0.0.1 par défaut ; mot de passe (`FLOWVIEW_PASSWORD`) à fixer avant de l'ouvrir sur un réseau, avec un avertissement s'il manque (fiche 0040) ; adresses de caméras contrôlées (pas d'adresse interne, pas de redirection, 60 Mo au plus) | ✅ ; **mot de passe obligatoire** dès que le service est exposé, puisque les images ne sont pas floutées |
| **Information des personnes** (art. 13) | Panneau près des caméras et mention sur le site de la station | À la charge de la station |
| **Droit d'opposition** (art. 21) | Il s'applique (§ 4) | À organiser avec la station |
| **Analyse d'impact (AIPD)** (art. 35.3.c) | Obligatoire pour une surveillance systématique, à grande échelle, d'une zone ouverte au public ✅ (veille Q7) | Version simplifiée au § 5 ; version complète **à faire avec le délégué à la protection des données de la station** |

## 4. L'écart avec l'énoncé et avec la position de la CNIL

**Ce que demandait le cadre**
- L'énoncé demande « aucune image stockée » (privacy by design).
- La veille (Q7) recommandait une image floutée unique, écrasée à chaque cycle.
- La fiche 0038 floutait les personnes côté serveur.

**Ce qui a été décidé (Romuald, fiche 0046)**
- **Pas de flou :** c'est la station qui possède ces images, et elle seule les traite.
- **Images gardées pendant la journée,** pour qu'un exploitant puisse revenir sur une image précédente. Par exemple : vérifier une alerte, ou comprendre un pic une heure après.

**Pourquoi ce choix se défend**
- **La station ne découvre rien de nouveau.** Elle publie déjà ces images en pleine résolution sur son site. FlowView lui en rend une copie réduite, pendant une journée, à elle seule.
- **Le chiffre se contrôle à l'œil.** Le modèle oublie environ une personne sur sept (rappel de 0,85 avec YOLO26s) et compte parfois un objet pour une personne (fiches 0044 et 0045). Un exploitant qui voit l'image juge lui-même si le chiffre tient. Un flou ne cacherait que les personnes détectées et laisserait nettes celles que le modèle a ratées : il donnerait une fausse impression de protection.
- **La conservation reste courte et automatique** : 24 heures, sans action humaine.

**Ce que ce choix coûte, à dire au jury**
- **Le régime « statistique » de la CNIL ne s'applique plus.** Pour un comptage statistique, la CNIL admet d'écarter le droit d'opposition, à condition d'effacer les images au plus vite et d'appliquer des garanties comme le floutage ou la baisse de définition ✅ (position sur les caméras « augmentées », juillet 2022, § 4.4). Garder les images une journée, sans flou, sort de ce cadre. De plus, FlowView déclenche des alertes, ce que la CNIL juge « généralement » non statistique ✅. Conséquence : le **droit d'opposition s'applique**, et l'**AIPD devient centrale**.
- **Une analyse par IA est un traitement distinct de la simple diffusion.** Que la webcam soit déjà publique ne dispense pas de base légale ✅ (avis du Conseil d'État cité par la CNIL, veille Q7).
- **Garde-fou qui compense :** l'accès au tableau de bord doit être fermé. Il est ouvert sur 127.0.0.1 par défaut ; un mot de passe est nécessaire dès qu'on l'ouvre sur un réseau.

## 5. Analyse d'impact simplifiée

| Risque pour les personnes | Vraisemblance | Mesures en place | Risque restant |
|---|---|---|---|
| Être reconnu sur une image gardée | Faible : la plupart des personnes font moins de 20 px de haut ; jusqu'à 77 px à Mont-Blanc | Réduction à 2 400 px ; effacement après 24 h ; accès réservé à la station | **Moyen** pour les personnes proches de la caméra de Mont-Blanc |
| Fuite des images (service exposé, poste volé) | Faible | Service local par défaut ; mot de passe ; aucune image dans Git ni dans les notebooks | Faible, si le mot de passe est fixé |
| Glissement d'usage : surveiller un salarié (perchman, pisteur) ou une personne | Moyen : l'image est gardée et nette ; le direct montre une personne suivie en temps réel | Pas d'identifiant gardé, pas de ré-identification, pas de zoom ; trajectoires jamais écrites ; finalité écrite (gestion des flux) ; 24 h seulement | **Moyen** : il repose sur le contrat et la loyauté de la station |
| Décision automatique sur les personnes | Nul | FlowView alerte un humain et n'agit sur rien | Nul |
| Erreur de comptage qui joue contre la sécurité (sous-comptage dans les foules) | Mesurée | Erreur publiée par seuil et par zone ; zones « tendance » signalées ; « pas de donnée » jamais confondu avec zéro | Connu et affiché |

## 6. Protection dès la conception : ce que le code garantit

| Garantie | Où | Vérifié |
|---|---|---|
| L'image en pleine résolution n'est jamais écrite | `app/service.py` (`measure`) : seule l'image annotée et réduite est enregistrée | ✅ revue du code |
| Images effacées après 24 h, décomptes gardés | `app/service.py` (`purge_images`) ; appelé après chaque mesure, après chaque appel à l'API et au démarrage | ✅ `tests/test_app.py` |
| Aucune donnée sur une personne en particulier | `app/inference.py` : seuls des totaux par classe et par zone sortent | ✅ revue du code |
| Mesures des caméras : aucun suivi d'une image à l'autre | Une mesure = une image fixe, toutes les 5 minutes | ✅ |
| Mode direct : numéros de suivi en mémoire seulement, aucune image écrite, seuls les totaux par minute gardés | `flowview/track.py`, `app/live.py` ; table `live_minutes` | ✅ revue du code ; `tests/test_track.py` vérifie les colonnes gardées |
| Service non exposé par défaut | `docker-compose.yml` publie le port sur 127.0.0.1 ; mot de passe facultatif, avertissement s'il manque (fiche 0040) | ✅ |
| Pas d'appel vers une adresse interne | `app/service.py` (`check_url`) | ✅ `tests/test_app.py` |
| Aucune image de webcam dans le dépôt public | `.gitignore` ; notebooks et MLflow sans image | ✅ vérifié à chaque commit |
| Flou possible sur demande | `annotate(..., blur=True)` floute les personnes comptées | ✅ testé ; **pas utilisé par le service** (fiche 0046) |

## 7. Licences

| Composant | Licence | Ce qu'elle impose |
|---|---|---|
| **Ultralytics** 8.4 (YOLO26, RT-DETR) et ses poids | **AGPL-3.0** ✅ (métadonnées du paquet) | Qui offre le service sur un réseau doit publier le code source complet sous AGPL. Sinon : licence commerciale d'Ultralytics |
| ultralytics-thop | AGPL-3.0 ✅ | Idem (dépendance d'Ultralytics) |
| PyTorch, torchvision | BSD-3-Clause ✅ | Mention de la licence |
| Flask, Werkzeug, Jinja2, pandas | BSD ✅ | Mention de la licence |
| APScheduler, Chart.js | MIT ✅ (Chart.js : 🔎 non relu ici) | Mention de la licence |
| Pillow | MIT-CMU ✅ | Mention de la licence |
| OpenCV, MLflow | Apache 2.0 ✅ | Mention de la licence et des changements |
| Jeu COCO (entraînement des poids) | Annotations CC BY 4.0 ; images sous les conditions Flickr de chaque auteur ✅ (veille Q3) | Citer COCO |

- **Pour le projet :** le dépôt est public, ce qui est compatible avec l'AGPL. Le dépôt n'a pas encore de licence ; il lui en faut une compatible, la plus simple étant l'AGPL-3.0 elle-même 🔎 *(proposé par l'agent, à décider par Romuald)*.
- **Pour un produit commercial fermé :** soit une licence commerciale d'Ultralytics, soit un modèle sous licence permissive. **RF-DETR (Apache 2.0)** est l'alternative relevée par la veille ✅ (Q1). Il faudrait alors refaire la comparaison du notebook 03, car RT-DETR-l y comptait moins bien que YOLO26.

## 8. AI Act (règlement 2024/1689)

| Question | Réponse | Source |
|---|---|---|
| Pratique interdite (art. 5) ? | Non : pas d'identification biométrique, pas de reconnaissance des émotions, pas de catégorisation des personnes | ✅ veille Q7 |
| Haut risque (annexe III) ? | Non : pas de biométrie ; les remontées mécaniques ne figurent pas dans les infrastructures critiques listées | 🔎 veille Q7 |
| Composant de sécurité d'une installation à câbles (annexe I, règlement 2016/424) ? | **Non, tant que FlowView ne commande pas la remontée.** Il informe un humain ; aucune sortie n'agit sur une installation | ✅ veille Q7 |
| Ce qui s'applique | **Art. 4, maîtrise de l'IA** (depuis le 02/02/2025) : les utilisateurs doivent savoir ce que vaut le chiffre. Le tableau de bord affiche les zones « tendance » et leur biais ; `docs/evaluation.md` et les notebooks publient l'erreur | ✅ |

## 9. Droits sur les images (projet d'école)

- **Usage pédagogique sans accord de la station** (fiche 0021) : les mentions légales des Arcs interdisent la réutilisation sans accord ✅. On ne prétend pas être couvert par une exception du droit d'auteur ; c'est une **limite** du projet.
- **Garde-fous :**
  - peu d'images ;
  - seulement les adresses chargées par le lecteur officiel (fiche 0024) ;
  - rien dans Git ;
  - source citée ;
  - suppression à la fin du projet.
- **Démo et soutenance sans flou** (décision de Romuald, fiche 0046) : les images sont montrées telles quelles, comme dans le produit. C'est la limite la plus exposée du projet d'école, puisque la station n'a pas donné son accord : à dire au jury. Le reste des garde-fous tient : rien dans Git, ni dans le README, ni dans les notebooks.
- **Pour un vrai FlowView :** un accord écrit avec la station est obligatoire. Elle est à la fois le client et la propriétaire des caméras.

## 10. Avant un vrai déploiement

1. Contrat de sous-traitance (art. 28) avec la station : finalité, durée de 24 h, sécurité, pas de réutilisation.
2. AIPD complète avec le délégué à la protection des données de la station, à partir du § 5.
3. Panneaux d'information près des caméras, et procédure pour le droit d'opposition.
4. Mot de passe obligatoire dès que le service est exposé, et accès en HTTPS.
5. Durée de conservation des décomptes, aujourd'hui illimitée. Ils ne concernent personne en particulier, mais une durée écrite reste une bonne pratique.
6. Licence : AGPL assumée (code publié), licence commerciale d'Ultralytics, ou changement de modèle.

## Sources
- Règlement (UE) 2016/679 (RGPD), art. 4, 5, 6, 13, 21, 25, 28, 32, 35 : <https://eur-lex.europa.eu/eli/reg/2016/679/oj>
- CNIL, *Caméras dites « augmentées » dans les espaces publics*, juillet 2022, § 4.4 : <https://www.cnil.fr/fr/cameras-dites-augmentees-dans-les-espaces-publics-la-position-de-la-cnil>
- CEPD, lignes directrices 3/2019 sur les dispositifs vidéo, v2.0 : <https://www.edpb.europa.eu/our-work-tools/our-documents/guidelines/guidelines-32019-processing-personal-data-through-video_fr>
- Règlement (UE) 2024/1689 (AI Act), art. 4, 5, annexes I et III : <https://eur-lex.europa.eu/eli/reg/2024/1689/oj>
- Licence AGPL-3.0 : <https://www.gnu.org/licenses/agpl-3.0.html> ; licences des paquets : métadonnées installées (`importlib.metadata`), relues le 2026-12-15.
- Veille Q1, Q3, Q7 et Q8 (`veille.md`) ; fiches 0021, 0024, 0038, 0040, 0043, 0044 et 0046.
