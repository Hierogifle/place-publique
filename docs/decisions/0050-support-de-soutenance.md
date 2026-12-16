# 0050 — Support de soutenance : 15 diapositives pour 10 minutes, aux couleurs de FlowView, sans image de webcam

- **Date :** 2026-12-16
- **Statut :** Version 1 rejetée par Romuald le 16/12 ; version 2 (scientifique, 33 diapositives) proposée par l'agent, à valider
- **Décideurs :** Romuald
- **S'appuie sur :** [0018](0018-pas-de-repartition.md) (chacun explique tout), [0046](0046-images-de-la-journee-sans-flou.md) (démo sans flou), `.agents/design.md` (direction validée le 2026-11-17)

## Contexte
Le point d'avancement (priorité 1.7) laissait deux choses pour la soutenance : les diapositives et la démo répétée. Romuald a demandé « ensuite ? » et veut que l'agent avance seul.

Deux sources ne donnent pas la même durée :
- l'énoncé V2 (`sujet/Place_Publique_V2.pdf`, section Rendu) : **10 minutes** de présentation devant un panel de clients et d'investisseurs, puis **5 minutes** de démo et des questions ✅ ;
- le support du kick-off (diapo 19) : **20 minutes** de présentation et **10 minutes** de démo en direct ✅.

`docs/sujet-recap.md` ne citait que la seconde.

## Décision de Romuald
Aucune pour l'instant : le support est à relire et à valider.

## Proposé par l'agent (appliqué)
- **Le support est un artifact Slides privé sur claude.ai**, pas un fichier du dépôt. Il s'exporte en PowerPoint ou en PDF. Il n'a pas d'image de webcam : les images ne sortent pas de la machine (fiche 0021), et la démo les montre en direct.
- **Calé sur 10 minutes**, la durée de l'énoncé : 14 diapositives d'environ 40 secondes, plus une diapositive de réserve pour les questions. Si le jury applique les 20 minutes du kick-off, le même déroulé tient en ralentissant sur les résultats et la normale.
- **Le déroulé :**
  1. le besoin ;
  2. ce que fait FlowView ;
  3. « il informe, l'humain décide » ;
  4. la chaîne de traitement ;
  5. les résultats S1 à S5 ;
  6. trois choix imposés par les mesures ;
  7. la normale ;
  8. l'honnêteté du chiffre ;
  9. le mode direct ;
  10. la vie privée ;
  11. la production ;
  12. les limites ;
  13. la démo ;
  14. en réserve, les questions probables.
- **Uniquement des chiffres mesurés**, repris du README, de `architecture.md`, de `conformite.md` et des fiches 0042 à 0049. Les deux courbes (normale, trou de « pas de donnée ») sont des schémas, marqués comme tels.
- **La direction artistique de FlowView** : papier, encre brune, ardoise, Inter et Alegreya, rouge réservé à l'alerte. Couverture : la journée vue de côté.
- **Des notes d'orateur sur chaque diapositive**, en phrases simples, pour que chacun puisse présenter n'importe quelle partie.
- **La démo en rejeu** (`python scripts/demo.py --keep`), lancée avant la soutenance. Le guide du formateur cite comme signal d'alerte « une démo qui dépend de la webcam en direct ».
- **La diapositive de réserve** reprend en substance les questions du guide du formateur, avec une réponse courte à chacune.

## Vérifié
- ✅ Chaque diapositive rendue dans un navigateur : rien ne déborde dans la bande du pied de page (bas du contenu ≤ 913 px pour une limite de 920 px). Les polices Inter et Alegreya se chargent.
- 🔎 Le rendu dans le lecteur de claude.ai n'a pas été vu par l'agent : le navigateur intégré n'y est pas connecté.

## Conséquences
- Romuald relit le support, puis choisit la durée (10 ou 20 minutes) avec le jury si besoin.
- **Démo à répéter :** une série enregistrée à l'avance, la coupure de la source, puis la page « En direct ». Le mode direct a besoin d'une vidéo réglée avec `FLOWVIEW_VIDEO`.
- `docs/sujet-recap.md` cite désormais les deux durées.

## Sources
- `sujet/Place_Publique_V2.pdf`, section Rendu et grille d'évaluation.
- `sujet/M2 Kick-off — Place Publique FlowView.pptx`, diapositive 19.
- Guide du formateur (`sujet/non_versionne/`, non versionné) : questions de soutenance et signaux d'alerte.

## Révision du 16/12 : version 1 rejetée, version 2 scientifique
**Romuald :** « ton diapo, il pue le slop IA » ; il veut « un diapo scientifique », avec une introduction qui mène à la problématique, puis la méthodologie, les résultats, leur interprétation, l'amélioration continue, et la démo à la fin. Il veut du concret, les images du projet, et surtout montrer « ce qui a pas fonctionné, les décisions qu'on a prises ». Le nombre de diapositives importe peu ; 15 minutes, c'est bien. Il veut aussi toutes les métriques que le plan demandait.

**Proposé par l'agent (appliqué, à valider) :**
- **33 diapositives**, d'environ 27 secondes chacune, en six parties : introduction et problématique, méthode, résultats, interprétation, production, démo.
- **Six échecs, chacun suivi de sa décision**, avec l'image du moment :
  - cadres → points (0028) ;
  - zones v1 → zones par piste (0030) ;
  - 8 classes → 1 (0031) ;
  - point d'annotation aux pieds → au milieu du corps, la zone restant décidée aux pieds (0032) ;
  - zones illisibles → zones v3 (0034) ;
  - image du direct à 600 px → image pleine résolution (0051).

  S'y ajoutent les zones v4 refusées (0042) et S5 redéfini après coup (0041).
- **Les images du projet** :
  - zones v1, v2 et v3 d'Arcabulle, tirées de l'historique Git ;
  - une capture CVAT ;
  - la même foule vue par la baseline (0 détection) et par le service (159) ;
  - les graphiques des notebooks 02 et 03 ;
  - les images analysées du direct du 16/12 ;
  - le tableau de bord en direct ;
  - la vidéo du suivi.

  Transitions : fondu, poussée, et « magic » sur la suite des zones.
- **Une diapositive « mesuré / pas mesuré »**, ligne par ligne d'après le plan. Elle dit ce qui manque : S7 pour les autres classes, le biais d'ancrage, le double comptage chiffré, le jeu de contrôle et la validation sur plusieurs jours de direct.
- **Images de webcam dans le support :** l'artifact est privé, et la soutenance se fait sans flou (fiche 0046). Les images restent hors de Git.
- **Démo en direct, sans rejeu :** le service tourne sur les trois webcams réelles des Arcs (fiche 0051).
