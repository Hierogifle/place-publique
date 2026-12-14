# 0036 — Les 216 images de la séance B sont corrigées par l'agent

- **Date :** 2026-12-14
- **Statut :** Acceptée (la méthode, les règles et les seuils marqués « proposé par l'agent » restent à valider)
- **Décideurs :** Romuald
- **Complète :** [0033](0033-correction-de-la-seance-a-par-l-agent.md) (même correction sur la séance A), [0034](0034-zones-v3-une-zone-une-decision.md) (zones v3), [0035](0035-double-comptage-10-images.md) (double comptage)

## Contexte
La séance B compte 216 images grisées hors zones v3, pré-annotées par YOLO26x : 14 365 points proposés. Comme pour la séance A, les corriger à la main point par point prendrait trop de temps.

## Décision (Romuald)
L'agent corrige les 216 images (« Commit et lance la correction »). Romuald compte 10 de ces images à l'aveugle (→ [0035](0035-double-comptage-10-images.md)). Sa correction n'est pas regardée avant que l'agent ait fini les siennes.

## Proposé par l'agent (méthode appliquée, à valider)
- **Même méthode pour les 216 images, y compris les 10 du double comptage.**
  - Ces 10 images n'ont pas reçu plus de soin que les autres.
  - Sinon, la comparaison avec le comptage de Romuald surestimerait la fiabilité des 206 autres.
- **Pas de balayage visuel complet**, contrairement à la séance A : il faudrait environ 30 planches par image à Arcabulle. Les oubliés sont cherchés par une deuxième passe du modèle. Le double comptage mesure ce qui reste oublié.
- **Étapes :**
  1. **Revue à l'œil des points peu sûrs de la 1re passe** (tuiles 1 280 px, confiance 0,20), sur des vignettes zoomées :
     - tous ceux de Grizzly et Mont-Blanc sous 0,40 ;
     - ceux d'Arcabulle sous 0,25.
     - Verdict : gardé, supprimé ou `incertain`.
  2. **Objets fixes :**
     - le point qui revient à Grizzly en (9 258, 1 194) est un arbre : ses 33 détections sont supprimées ;
     - le point qui revient à Arcabulle vers (12 250, 1 970) est le télésiège, avec de vraies personnes assises : il est gardé.
  3. **Doublons :** les 518 paires de points très proches sont presque toutes de vraies personnes côte à côte. 2 doublons sont supprimés et 2 cas passent en `incertain`.
  4. **Deuxième passe du modèle :** tuiles de 640 px agrandies à 1 280, confiance 0,10, tuiles grises sautées. Elle donne 3 585 nouveaux candidats, après dédoublonnage à 8 px ou 70 % de la hauteur.
     - Un échantillon de 16 par caméra et par tranche de confiance mesure leur justesse (tableau ci-dessous).
     - Les tranches utiles sont vérifiées une par une sur vignette : 1 627 candidats.
  5. **Classes autres que `personne` :**
     - 7 vrais chiens sont gardés en `animal` ;
     - 13 « véhicules » supprimés (pylônes, cabines, une luge de secours).
  6. **Règle de taille** (reprise de 0033) : une personne de moins de 10 px de haut est `incertain` (278 points).
- **Candidats de la 2e passe non vérifiés un par un :**

  | Groupe | Candidats | Échantillon : vrais / douteux / faux | Traitement |
  |---|---:|---|---|
  | Arcabulle < 0,20 | 1 174 | 3 / 12 / 1 sur 16 | Non ajoutés : environ 220 personnes sûres manquent |
  | Mont-Blanc < 0,20 | 494 | 1 / 8 / 7 sur 16 | Non ajoutés : environ 30 manquent |
  | Grizzly < 0,40 | 146 | 0 / 7 / 25 sur 32 | Non ajoutés (surtout des arbres) |

- **Contrôles sur les points non revus de la 1re passe** (48 vignettes au hasard par groupe) :
  - confiance ≥ 0,40 : 0 faux et 2 douteux sur 48 ;
  - Arcabulle entre 0,25 et 0,40 : 0 faux et 4 douteux sur 48.

## Résultat (14/12/2026)
- **Bilan :**
  - 14 365 points avant, 15 664 après ;
  - 140 supprimés ;
  - 200 passés en `incertain` ;
  - 1 439 ajoutés par la 2e passe, dont 841 sûrs et 598 `incertain` ;
  - 278 points de moins de 10 px passés en `incertain`.
- **La 1re passe oubliait des personnes bien visibles** (840 sûres, surtout dans les foules d'A1 et en A4). Seule, elle sous-comptait d'au moins 6 %.

| Zone | Points | Dont 2e passe | Incertains |
|---|---:|---:|---:|
| A1 | 8 138 | 775 | 2 % |
| A2 | 894 | 68 | 11 % |
| A3 | 1 277 | 152 | 13 % |
| A4 | 1 779 | 265 | 24 % |
| G1 | 472 | 6 | 1 % |
| G2 | 299 | 4 | 2 % |
| G3 | 44 | 8 | **52 %** |
| M1 | 1 254 | 17 | 0 % |
| M2 | 1 442 | 135 | 11 % |
| hors v3 | 58 | 9 | 5 % |

- **Fichiers hors Git :**
  - points corrigés : `data/reference/sessions/B_reference_corrige.json` ;
  - journal par image : `B_reference_correction_log.json` ;
  - outils, verdicts et planches : `B_work/`.
- **Envoi dans CVAT (vérifié) :** tâche 6 « B - référence corrigée par l'agent (216) » du projet 1, job 6. Elle contient 15 664 points (15 657 `personne`, dont 1 076 `incertain`, et 7 `animal`), identiques point par point au fichier local.

## Conséquences
- **Risque de circularité,** comme pour la séance A : la vérité terrain vient d'un modèle et d'une IA qui le corrige. Le double comptage de Romuald le mesure sur 10 images.
- **Sous-comptage résiduel attendu à Arcabulle :**
  - les candidats faibles non ajoutés (environ 220 personnes sûres, soit environ 1,5 % du total) ;
  - les personnes que ni l'une ni l'autre passe n'a vues.
  - Le double comptage dira si cela dépasse le critère de 0035.
- **G3 n'est pas une zone fiable :** 52 % d'incertains sur 44 points. On l'avait déjà vu sur la séance A (33 %). À trancher avec Romuald : garder G3 comme limite ou la retirer des scores.
- **A4 est à la limite :** 24 % d'incertains, juste sous le seuil d'un quart proposé dans 0033.
