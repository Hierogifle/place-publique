# 0029 — La séance A est pré-annotée par un modèle, puis corrigée par Romuald

- **Date :** 2026-11-19
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Modifie :** [0025](0025-pre-annotation-et-taille-du-jeu.md), point 4 (24 images comptées sans aide)

## Contexte
Même par points et dans des zones (fiche [0028](0028-zones-de-comptage-et-points.md)), le comptage sans aide reste trop long. Une seule découpe, ARC-08 Z1, contient **241 personnes**. Romuald a compté ARC-03 (69 cadres), puis ARC-08 Z1 (241 points) et ARC-08 Z2 (21 points), avant de décider de passer à la pré-annotation.

## Décision
- **Les 43 découpes restantes** de la tâche « A - zones (points) » sont pré-annotées par un modèle, puis corrigées par Romuald.
- **ARC-03, ARC-08 Z1 et ARC-08 Z2** restent comptées sans aide. Elles servent de **contrôle** : on les pré-annote à part et on compare la pré-annotation au comptage de Romuald.

## Limite (signalée par l'agent, à dire au jury)
- Le biais d'ancrage, c'est-à-dire l'influence des propositions du modèle sur la correction, n'est mesuré que sur ces 3 découpes de contrôle (environ 330 personnes, une seule journée d'Arcabulle). La mesure est indicative.
- Risque : la vérité terrain peut garder les oublis du modèle de pré-annotation.
- Atténuations proposées par l'agent :
  - un modèle de pré-annotation plus fort que la baseline et différent d'elle (grand modèle, tuiles, GPU) ;
  - un seuil de confiance bas ;
  - la consigne de balayer toute la zone ;
  - la publication du taux de correction (points supprimés, ajoutés, reclassés).
