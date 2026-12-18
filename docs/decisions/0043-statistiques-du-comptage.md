# 0043 — Statistiques du comptage : incertitude, tests et appariement (notebook 02)

- **Date :** 2026-12-15
- **Statut :** Acceptée (Romuald : « Oui, le notebook ») ; méthode proposée par l'agent
- **Décideurs :** Romuald
- **Suite de :** [0026](0026-seuil-d-acceptabilite.md) (intervalles par bootstrap exigés), [0041](0041-tuiles-agrandies-et-seuils-par-camera.md) (moitié test), [0042](0042-zones-v3-marge-et-statut-mesure.md) (zones v3.1)

## Contexte
Le notebook 01 dit si le modèle passe les seuils, mais sans incertitude. Or `evaluation.md` exige un intervalle de confiance à 95 % pour chaque mesure. Il ne dit pas non plus où ni pourquoi le modèle se trompe.

## Proposé par l'agent (appliqué)
- **Images :**
  - les chiffres qui jugent viennent de la moitié test de la fiche 0041, jamais vue par le réglage ;
  - les cartes des erreurs, qui décrivent sans juger, utilisent toutes les images de jour de la séance B.
- **Incertitude :** bootstrap par image, 2 000 tirages, graine fixe.
- **Tests :**
  - comparaison de deux réglages : Wilcoxon apparié, sur les mêmes images ;
  - effet d'un facteur (moment, affluence, caméra) : Kruskal-Wallis, p-valeur par 5 000 permutations, correction de Holm.
- **Accord :** Pearson, Spearman, et **R² sur y = x** plutôt qu'un R² ajusté, qui cacherait un biais. Bland-Altman en écart relatif, parce que l'erreur grandit avec la foule.
- **Appariement des boîtes :**
  - un à un, le plus grand nombre de paires puis les plus serrées, résolu exactement par la méthode hongroise ;
  - même rayon que les cartes de qualité : max(8 px ; 0,7 × la hauteur de la personne) ;
  - écart avec l'appariement glouton : +0,6 % de paires.
- **Sans scipy :** tout est codé avec numpy dans `flowview/stats.py` et testé (`tests/test_stats.py`, dont un exemple de manuel pour Wilcoxon et une vérification de la méthode hongroise par force brute).
- **Vie privée :** aucune image de webcam dans le notebook, qui est public. Les figures montrent des chiffres et le contour des zones.

## Résultats (moitié test)
- **Seuils :** les cinq tiennent. S1, S3, S4 et S5 tiennent même à la borne défavorable de leur intervalle. **S2 non** : 1,13, intervalle [0,53 ; 1,87], sur 15 images seulement.
- **Accord :** Spearman 0,995, R² sur y = x 0,98. Bland-Altman : biais −0,3 %, limites d'accord −29 % et +28 % par image.
- **Étape 1.8 :** l'erreur médiane passe de 16,7 % à 8,1 %. Le gain est démontré : Wilcoxon p = 4·10⁻⁵, gain médian par image de 8,6 % [2,6 % ; 14,2 %].
- **Grizzly à 0,25 :** non démontré sur la moitié test (p = 0,26, 9 images qui changent).
- **Zones :**
  - **A2 en tendance confirmé :** biais −28 % [−39 % ; −18 %].
  - **A1 et M1 à surveiller :** +11,5 % [+7 % ; +16 %] et −13 % [−18 % ; −8 %].
- **Boîtes :** précision 0,81, rappel 0,83. Le rappel est de 43 % sous 10 px et d'au moins 88 % au-dessus de 40 px. Seulement 3 personnes retrouvées sur 6 228 tombent dans une autre zone que la leur.
- **Robustesse :** pas d'effet démontré du moment, de l'affluence ni de la caméra (p corrigé 0,49), avec une puissance faible.

## Limites
- **Vérité terrain :** elle vient de YOLO26x corrigé. Une personne oubliée par les deux modèles n'est vue nulle part, ce qui surestime un peu le rappel.
- **Météo :** elle n'est pas notée pour les images de référence, donc son effet n'est pas testable.
- **Petits groupes :** la moitié test compte environ 20 images par groupe, donc un effet modéré passerait inaperçu.

## Sources
- `notebooks/02_statistiques.ipynb` (écrit par `scripts/make_stats_notebook.py`).
- `flowview/stats.py`, `flowview/study.py`, `tests/test_stats.py`.
