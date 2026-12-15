# 0037 — Romuald contrôle les points de l'agent au lieu de compter à l'aveugle

- **Date :** 2026-12-14
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Modifie :** [0035](0035-double-comptage-10-images.md) (comptage à l'aveugle). **Revient à :** [0033](0033-correction-de-la-seance-a-par-l-agent.md) (l'agent pose les points, Romuald contrôle)

## Contexte
L'agent a corrigé les 216 images de la séance B (→ [0036](0036-correction-de-la-seance-b-par-l-agent.md)) et a envoyé les points dans CVAT (tâche 6). La fiche 0035 prévoyait que Romuald compte 10 de ces images à l'aveugle, sur des images sans points.

## Décision (Romuald)
« Tu poses les points et moi je contrôle, comme c'était prévu au départ. » Il n'y a pas de comptage à l'aveugle. Romuald contrôle les points de l'agent sur les **10 images déjà tirées au sort** (`data/reference/double_count.csv`), directement dans la tâche CVAT 6. Il supprime les faux, ajoute les oubliés et coche `incertain` quand il hésite.

## Proposé par l'agent (à valider)
- **Mesure :** l'agent compare la version contrôlée par Romuald à sa propre version (`B_reference_corrige.json`), image par image et zone par zone. Il compte les ajouts, les suppressions et les changements d'`incertain`.
- **Critère repris de 0035 :**
  - un écart moyen de 1 personne par image au plus ;
  - au-delà de 10 % sur les images d'au moins 5 personnes, la méthode est revue.
- **Images corrigées par Romuald :** ses corrections deviennent la vérité terrain de ces 10 images.

## Conséquences
- **Biais d'ancrage :** voir les points déjà posés fait rater des oubliés. Le contrôle sous-estime donc le taux d'oubli, alors que le comptage à l'aveugle le mesurait. Il faudra le dire dans le rapport.
- **La tâche CVAT 5** (« B - comptage à l'aveugle (10) ») ne sert plus.
