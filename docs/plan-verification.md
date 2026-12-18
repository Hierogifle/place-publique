# Plan de vérification — on reprend depuis l'énoncé

*18/12/2026. Sources : l'énoncé `sujet/Place_Publique_V2.pdf` (13 pages) et le guide du formateur (`sujet/non_versionne/`, hors Git), relus en entier. Les états viennent de ce que je sais du dépôt : ✅ déjà vérifié, 🔎 à revérifier, ❌ manquant. Chaque ligne se revérifie pour de vrai avant d'être cochée.*

## 1. Ce qui est noté (grille de l'énoncé, sur 20)

| Critère | Points | Ce que le jury regarde |
|---|---|---|
| Comptage et évaluation | 5 | Jeu de référence, vérité terrain, baseline, erreurs par classe, seuils justifiés, analyse des cas ratés |
| Application | 5 | Service, planification, robustesse aux pannes, frontend, alerte, démo en rejeu |
| Ingénierie | 3 | Tests, Docker, CI verte, dépôt propre et reproductible |
| Veille, conformité, architecture | 4 | Sources fiables, RGPD/AI Act, licence, architecture et dérive |
| Soutenance | 3 | Clarté, démo, réponses individuelles |

- La note est collective, puis **ajustée pour chacun d'après l'historique Git et ses réponses**.
- Les « pour aller plus loin » ne rapportent des points **que si les 3 paliers sont validés**.
- Soutenance : **10 min de présentation devant un panel « clients et investisseurs », 5 min de démo, puis des questions**. Chaque membre doit pouvoir expliquer n'importe quelle partie.

## 2. Les mots à bien maîtriser

Dis-moi si un mot ne veut pas dire pour toi ce qui est écrit ici : c'est là que le jury peut piéger.

| Mot | Ce qu'il veut dire ici | Piège |
|---|---|---|
| **Jumeau numérique** | Copie numérique de la station (relief, remontées, caméras) qui reflète son état réel en continu. Aujourd'hui : supervision seulement ; demain, peut-être des commandes. | Ne pas dire « CRM » (gestion de la relation client). |
| **Occupation / flux** | Une image toutes les 5 min donne une **occupation** : combien de personnes à cet instant. Un **flux** (combien sont passées) demande du suivi d'objets et une ligne de comptage. | Le guide du formateur insiste : ne jamais écrire « visiteurs de la journée » à partir de photos. Nos passages en direct sont un flux ; nos webcams photo, une occupation. |
| **Jeu de référence figé** | Images choisies au début et jamais modifiées ensuite ; c'est notre jeu de test. | Ne pas y toucher après avoir vu les résultats ; éviter les images consécutives presque identiques. |
| **Vérité terrain** | Ce qu'un humain compte ou annote à la main, qui sert de référence. | Nos points aujourd'hui, nos rectangles bientôt. |
| **Baseline** | Le modèle pré-entraîné utilisé tel quel, sans entraînement : le point de départ de la comparaison. | |
| **Fine-tuning** | Réentraîner un modèle déjà entraîné (ici sur COCO) sur nos propres images annotées. | Le guide : « exigez qu'il soit justifié par une **classe manquante**, pas par une envie d'entraîner ». Dameuse et motoneige ne sont pas dans COCO, donc c'est justifié. Pour les personnes, il faudra prouver par une mesure ce que le réentraînement corrige (skieurs lointains, sapins comptés). |
| **Hyperparamètre / réglage d'inférence** | Un **hyperparamètre** se fixe avant l'entraînement (taux d'apprentissage, nombre d'époques, augmentations). Un **réglage d'inférence** se fixe à l'utilisation (seuil de confiance, NMS, tuiles). | On a réglé des réglages d'inférence, pas encore d'hyperparamètres. |
| **Optuna** | Bibliothèque qui cherche automatiquement les meilleurs réglages, en essayant intelligemment des combinaisons. | On règle sur une partie des images et on juge **une seule fois** sur une autre partie. |
| **Entraînement / validation / test** | On apprend sur l'entraînement, on choisit les réglages sur la validation, on juge une seule fois sur le test. | Fuite : des images presque identiques de part et d'autre gonflent les scores. |
| **IoU** | Recouvrement entre le rectangle trouvé et le vrai (0 = aucun, 1 = parfait). | |
| **Précision / rappel / F1** | Précision : parmi les cadres trouvés, combien sont justes. Rappel : parmi les vraies personnes, combien sont trouvées. F1 : les deux en un seul chiffre. | |
| **mAP50 / mAP50-95** | Note moyenne de détection : un cadre compte s'il recouvre la vraie personne à au moins 50 % (mAP50), ou en moyenne sur des seuils de 50 à 95 % (mAP50-95). | Veille Q2 : **un bon mAP ne garantit pas un bon comptage** (exemple : les lointains manqués en forte affluence). |
| **MAE, biais, erreur relative médiane** | MAE : écart moyen en nombre de personnes. Biais : on compte trop (+) ou trop peu (−). Erreur relative médiane : l'écart en %, sur l'image du milieu. | Ce sont les métriques du client. |
| **Seuil de confiance / NMS / tuiles** | Seuil : la certitude minimale pour garder un cadre. NMS : fusion des cadres en double. Tuiles : l'image géante découpée en morceaux pour voir les petits skieurs. | Le seuil se règle sur le jeu de référence, jamais à l'œil. |
| **Rejeu** | Rejouer le jeu de référence comme si c'était un flux, pour montrer 48 points sans attendre 48 h. | |
| **« Pas de donnée »** | Caméra muette, donc on enregistre une absence, pas un zéro. | Un zéro trompeur est une erreur, dit l'énoncé. |
| **Dérive** | Les données changent (lumière, neige, nouvel angle) et le modèle se trompe plus. Il faut des signaux mesurables et une règle de réentraînement. | |
| **AGPL-3.0** | Licence d'Ultralytics : un produit fermé doit payer la licence commerciale ou publier son code. | Il faut proposer une alternative à licence permissive. |
| **Base légale, minimisation, AIPD** | RGPD : pourquoi on a le droit de traiter (base légale), ne garder que le nécessaire (minimisation), analyse d'impact (AIPD). | Nous gardons les images 24 h sans flou : il faut savoir le défendre. Le guide préfère « aucune image stockée ». |
| **AI Act** | Le simple comptage relève normalement du risque minimal, sans identification biométrique. | Il faut le **démontrer**, pas l'affirmer. |
| **Edge** | Le calcul se fait sur place, dans un boîtier à la station, plutôt que dans le cloud. | |
| **Latence / tampon de retard** | Temps de traitement d'une image par le modèle. On retarde la vidéo de ce temps pour que les cadres tombent sur la bonne image. | |
| **Vocabulaire ouvert (open-set)** | Modèle à qui l'on donne des mots (« dameuse ») et qui cherche ces objets sans entraînement (YOLOE, YOLO-World). | C'est exactement le premier « pour aller plus loin » de l'énoncé. |

## 3. Exigence par exigence

### Palier 1 — Un comptage mesuré
| Exigence | Preuve attendue | État | Comment on vérifie |
|---|---|---|---|
| Jeu de référence figé, au moins 100 images variées | Liste figée et empreintes | ✅ 270 images, empreintes SHA-256 | Recalculer les empreintes : aucune image modifiée |
| Vérité terrain sur au moins 50 images | Comptes à la main | ✅ 216 images en points ; rectangles en cours | Comptes cohérents avec les sessions ; contrôle de Romuald |
| Baseline pré-entraînée, sans fine-tuning | Notebook | ✅ notebook 01 | Relancer depuis zéro, mêmes chiffres |
| MAE et biais par classe, les 10 pires images analysées | Tableau d'erreurs | 🔎 | Les retrouver dans le notebook, avec une explication pour chaque image |
| Seuil d'acceptabilité écrit avant les résultats, justifié par l'usage | Fiche 0026 (S1–S5) | ✅ | Dates : seuil écrit avant le premier résultat |
| Veille v1 : Q1 à Q3 | `veille.md` | 🔎 contenu écrit, **auteurs vides** | L'énoncé exige au moins 2 questions rédigées et défendues par chaque membre |

### Palier 2 — Un service de bout en bout
| Exigence | Preuve attendue | État | Comment on vérifie |
|---|---|---|---|
| Lire une image ou un flux, appliquer le modèle via une API, renvoyer l'image annotée et le décompte, stocker dans SQLite | Code et API | ✅ | Appeler l'API sur une image de test |
| Intervalle configurable ; réessais ; « pas de donnée » | APScheduler, 3 essais | ✅ | Couper une source : trou visible, pas de zéro |
| Frontend : ajouter une webcam (URL, nom, lieu), choisir les classes, graphiques, dernière image annotée | Pages | 🔎 | Ajouter une webcam devant le jury, sans toucher au code |
| **Chart.js pour les graphiques** | Contrainte technique de l'énoncé | ⚠️ **remplacé le 17/12 par un graphique maison en SVG** | À trancher par Romuald : revenir à Chart.js, ou garder le graphique maison et le justifier |
| Alerte simple visible | Tableau de bord | ✅ ± 2 écarts types | La montrer en rejeu |
| Fine-tuning seulement si une classe manque ; avant/après dans MLflow | Notebook et MLflow | ❌ pas encore | En cours : dameuse ou motoneige (classe manquante), et rectangles des personnes avec gain mesuré |
| Veille v2 : Q4 | `veille.md` | 🔎 | |
| **Validation :** ajout d'une webcam, série d'au moins 48 points par rejeu, source coupée avec trou visible | Démo | 🔎 `scripts/replay.py` existe | Refaire la démo complète et chronométrée |

### Palier 3 — Fiabiliser et cadrer
| Exigence | Preuve attendue | État | Comment on vérifie |
|---|---|---|---|
| Tests : comptage par classe, erreurs, routes de l'API | `tests/` | ✅ 111 tests | Vérifier que les 3 thèmes y sont |
| Dockerfile ou docker compose ; CI qui teste et construit l'image | Workflows | 🔎 | **CI verte** sur la branche rendue |
| `conformite.md` : RGPD, AI Act, privacy by design, licence du modèle et alternative permissive | Document | 🔎 écrit pour 3 webcams | Le mettre à jour (10 caméras, direct, images gardées) |
| `architecture.md` : architecture scalable, signaux de dérive, déclencheurs de réentraînement | Document | 🔎 | Signaux calculables, règle de réentraînement claire |
| Veille v3 : Q5 à Q8 | `veille.md` | 🔎 | |
| **Validation :** CI verte et `docker compose up` depuis un clone vierge | Démo | 🔎 jamais refait depuis les livecams | Cloner à neuf dans un autre dossier et lancer |

### Rendu
| Exigence | État | Comment on vérifie |
|---|---|---|
| Le code est rendu sur le dépôt GitHub de l'équipe | ❌ **`main` ne contient que le premier commit et le sujet** ; tout est dans les PR #13 à #18, ouvertes et empilées, et dans du travail non commité | Fusionner dans l'ordre, puis vérifier `main` sur GitHub |
| README qui lance le projet depuis un clone vierge | 🔎 | Le suivre à la lettre sur un clone neuf |
| Notebooks d'entraînement et d'évaluation | 🔎 pas d'entraînement encore | |
| Tableau d'erreurs par classe et définition des seuils | 🔎 | |
| Tests et workflow CI | 🔎 | |

### Pour aller plus loin (ne compte que si les 3 paliers sont validés)
| Piste de l'énoncé | Chez nous |
|---|---|
| Détection à classes ouvertes : signaler un objet inconnu, boucle de réannotation | C'est la recherche de classes du week-end avec YOLOE ; à présenter sous ce nom |
| gunicorn (+ Nginx) et test de charge | ❌ (waitress, car gunicorn ne tourne pas sous Windows ; il tourne dans Docker) |
| Indicateurs de dérive réels suivis dans MLflow, avec alerte | ❌ |

## 4. Ce que le guide du formateur nous apprend (et qui nous concerne)
- **« Une démo qui dépend de la webcam en direct » est un signal d'alerte.** Il faut une démo de secours en rejeu, prête à tourner sans Internet.
- **Questions types à préparer, une réponse chiffrée chacune :**
  - quelle erreur relative sur la classe principale, et est-ce acceptable ?
  - montrez une image où il se trompe, et pourquoi ;
  - si on double l'intervalle d'analyse, que perd le client ?
  - qu'est-ce qui empêche de dire combien de personnes sont passées dans la journée ?
  - que se passe-t-il l'hiver quand la lumière change, et quel signal vous alerte ?
  - quelle donnée personnelle stockez-vous exactement, et pourquoi ?
- **Les mêmes classes sur toutes les caméras**, sinon la solution n'est plus générique : une nouvelle classe doit avoir du sens pour toute la station.
- **Docker :** torch en version processeur et un modèle léger, sinon l'image pèse plusieurs Go et la CI devient très lente.
- **Veille :** ce qui distingue un bon compte rendu :
  - un tableau chiffré avec des sources primaires (Q1) ;
  - la différence entre mAP et erreur de comptage (Q2) ;
  - deux mesures concrètes d'augmentation ou d'adaptation (Q3) ;
  - un schéma d'architecture avec ses limites (Q4) ;
  - un vrai usage de MLflow (Q5) ;
  - des signaux de dérive calculables (Q6) ;
  - des références réglementaires datées (Q7) ;
  - une position argumentée (Q8).
- **Historique Git :** c'est lui qui ajuste la note de chacun.

## 5. Ordre d'attaque
1. **Les mots** (section 2) : Romuald relit et me dit ceux qui ne collent pas à ce qu'il entendait.
2. **Rendu et Git** : fusionner les PR #13 à #18, puis commiter le travail en cours. Sans ça, le jury ne voit presque rien.
3. **Palier 1** : empreintes du jeu figé, notebook 01 relancé, tableau MAE et biais, 10 pires images expliquées.
4. **Palier 2** : démo complète (ajout de webcam, 48 points en rejeu, coupure) ; décision sur Chart.js.
5. **Palier 3** : CI verte, clone vierge avec `docker compose up`, `conformite.md` et `architecture.md` mis à jour.
6. **Veille** : chaque question avec son auteur (au moins 2 par membre, exigence de l'énoncé) et les attendus du guide.
7. **En parallèle, dans les 3 autres conversations :** rectangles, métriques et Optuna ; tuyauterie et latence ; enregistrement et classes. Leurs résultats viennent ensuite compléter les paliers 1 et 2 (fine-tuning avant/après dans MLflow).
8. **Soutenance** : démo de secours en rejeu, réponses chiffrées aux questions types.
