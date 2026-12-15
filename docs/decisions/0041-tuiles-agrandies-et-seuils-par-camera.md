# 0041 — Tuiles de 640 px agrandies, seuils par caméra, et S5 mesuré en excès

- **Date :** 2026-12-15
- **Statut :** Acceptée pour S5 (décision de Romuald) ; réglages de détection proposés par l'agent, à valider
- **Décideurs :** Romuald
- **Suite de :** [0026](0026-seuil-d-acceptabilite.md) (seuils S1 à S5), étape 1.5 du palier 1

## Contexte
Par tuiles de 1 280 px, au seuil de confiance 0,25 fixé avant les résultats, la baseline tenait 3 seuils sur 5 :
- **S3 :** sous-comptage de −16 %, venu des skieurs lointains. Le rappel est de 11 % sous 10 px et de 49 % entre 10 et 20 px.
- **S5 :** environ 1 détection par image hors des heures d'exploitation.

## Décisions (Romuald)
- « Oui, vas-y » : corriger S3 et S5 en mesurant, sans choisir les seuils sur les images qui servent à les juger.
- « Oui, adopte-la » : **S5 mesure désormais l'excès de détections sur le nombre vrai**, par image hors des heures d'exploitation, max(0, compté − vrai), avec le même seuil de 0,5 (`evaluation.md` modifié).

## Proposé par l'agent (à valider)
- **Détection :**
  - **tuiles de 640 px agrandies à 1 280 px**, ce qui rend les personnes lointaines deux fois plus hautes pour le modèle ;
  - **seules les tuiles qui touchent une zone** sont traitées. Une personne comptée a les pieds dans une zone, donc aucune personne comptée n'est perdue ;
  - **coût mesuré :** 5,4 s par image à Arcabulle contre 3,9 s avant (GPU, modèle chargé), et 2,5 s à Grizzly et Mont-Blanc.
- **Seuils réglés sur la moitié des images, jugés sur l'autre moitié :**
  - **découpage :** une image sur deux, dans chaque caméra × moment × niveau d'affluence (131 pour le réglage, 109 pour le test) ;
  - **le jour, un seuil par caméra :** Arcabulle 0,15, Grizzly 0,35, Mont-Blanc 0,20. Grizzly est passé ensuite à 0,25, une fois G3 retirée (fiche [0042](0042-zones-v3-marge-et-statut-mesure.md)) ;
  - **hors des heures d'exploitation** (9 h 00 à 16 h 30, comme le plan de tirage) : 0,35.
  - Le seuil plus haut à Grizzly écarte les **petits conifères isolés**. Sur les images presque vides, ils sont pris pour des skieurs.
- **Service :** les réglages sont dans `configs/detector.json` et le service les applique. Ses comptes sont identiques à ceux de l'évaluation sur 3 images contrôlées.
- **Écartée :** l'union des deux passes (1 280 et 640). Elle fait moins bien, parce que les fausses détections s'additionnent sur les images presque vides (S2 : 1,64 ❌).

## Résultat sur la moitié test (jamais vue par le réglage)
| | S1 ≤ 20 % | S2 ≤ 1,5 | S3 ±10 % | S4 ≤ 25 % | Ancien S5 ≤ 0,5 | S5 (excès) ≤ 0,5 |
|---|---|---|---|---|---|---|
| Tuiles 1 280, 0,25 partout | 18,7 % ✅ | 1,29 ✅ | −14,0 % ❌ | 23,9 % ✅ | 1,83 ❌ | — |
| Tuiles 1 280, seuils par caméra | 9,2 % ✅ | 1,07 ✅ | −2,9 % ✅ | 11,1 % ✅ | 2,52 ❌ | 0,87 ❌ |
| **Tuiles 640 ×2, seuils par caméra** | **10,1 % ✅** | **1,36 ✅** | **+0,3 % ✅** | **13,5 % ✅** | 1,96 ❌ | **0,30 ✅** |

Le test compte 72 images à au moins 5 personnes, 14 en dessous, 24 en forte affluence et 23 hors des heures d'exploitation.

## Pourquoi S5 a changé
S5 compte comme fausse toute détection hors des heures d'exploitation. Or ces images comprennent le **crépuscule**, où il y a de vrais skieurs : MTB-69 en compte 21, et le modèle en trouve 16. S5 pénalise donc des personnes réelles.

**Décision de Romuald :** mesurer l'**excès** de détections sur le nombre vrai, par image hors des heures d'exploitation, avec le même seuil de 0,5.
- **Ce qui change :** la formule de S5 dans `evaluation.md`. `evaluation.md` disait déjà que la vérité terrain compte le personnel réel ; la nouvelle formule en tire la conséquence.
- **Ce qui ne change pas :** le seuil de 0,5 et les images.
- **Honnêteté du pré-enregistrement :** le changement est décidé **après** avoir vu les résultats. Il est donc daté, motivé, et l'ancienne mesure reste affichée à côté, dans le notebook et ici. Sous l'ancienne formule, le modèle échouerait (1,96).

## Limites
- **Petite moitié test :** S2 n'y repose que sur 14 images ; un écart de quelques détections suffit à le faire basculer.
- **Seuil de Grizzly :** il soigne un symptôme, les conifères. Le vrai remède est un réentraînement avec ces cas comme exemples négatifs, au palier 3.
- **Panoramas :** ils ne sont pas alignés au pixel d'une prise à l'autre, ce qui interdit un masque fixe des faux positifs.
