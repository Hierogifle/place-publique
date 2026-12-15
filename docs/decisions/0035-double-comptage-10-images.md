# 0035 — 10 images comptées à l'aveugle par Romuald, contre la vérité terrain corrigée par l'agent

- **Date :** 2026-12-14
- **Statut :** Modifiée par [0037](0037-controle-des-points-au-lieu-du-comptage-a-l-aveugle.md) (contrôle des points au lieu du comptage à l'aveugle)
- **Décideurs :** Romuald
- **Applique :** l'étape 1.4 du [palier 1](../palier-1.md) (10 images comptées deux fois). **Répond à :** [0033](0033-correction-de-la-seance-a-par-l-agent.md) (risque de circularité)

## Contexte
La vérité terrain est corrigée par l'agent, à partir des propositions d'un modèle (fiche 0033). Elle peut hériter des angles morts de ce modèle, et la baseline (YOLO26n) est de la même famille que le modèle de pré-annotation (YOLO26x) : ils risquent de rater les mêmes personnes. Le biais d'ancrage de la séance A n'a été mesuré que sur 3 découpes ([evaluation.md](../evaluation.md) § 4 bis). Il faut donc une mesure **indépendante** de la vérité terrain.

## Décision (Romuald)
- **Tirage validé** des 10 images à compter deux fois, parmi les 216 images de référence qui restent après la séance A : `data/reference/double_count.csv` (versionné).
- **Romuald les compte lui-même, à l'aveugle** : sans pré-annotation, dans une tâche CVAT à part, avant de voir les points de l'agent sur ces images.
- L'agent les corrige comme les autres, sans voir le comptage de Romuald.

## Proposé par l'agent (méthode du tirage)
- **Images de jour seulement** (matin, midi, après-midi) : la nuit, les zones sont souvent vides et l'écart ne mesurerait rien.
- **Strates :** une image par niveau d'affluence du manifeste (haute, moyenne, basse) et par caméra, plus une image haute sur Arcabulle, qui a 4 zones. Les strates viennent du manifeste, pas du modèle.
- **Graine :** 20261214 (Python `random.Random`, choix dans la liste triée des fichiers de chaque strate).

| Caméra | Images |
|---|---|
| Arcabulle | ARC-11 (haute), ARC-43 (haute), ARC-64 (moyenne), ARC-16 (basse) |
| Grizzly | GRZ-09 (haute), GRZ-36 (moyenne), GRZ-27 (basse) |
| Mont-Blanc | MTB-09 (haute), MTB-71 (moyenne), MTB-64 (basse) |

## Conséquences
- **Critère** ([evaluation.md](../evaluation.md) § 4) : écart moyen ≤ 1 personne par image entre les deux comptages, zone v3 par zone v3. Si l'écart dépasse 10 % sur les images à 5 personnes ou plus, on revoit le protocole avant de conclure.
- **Si l'agent compte systématiquement moins que Romuald,** sa correction hérite des oublis du modèle : on le dira, et on corrigera les zones concernées.
- Les images de contrôle (30, autres caméras sans zones) ne sont pas concernées.
