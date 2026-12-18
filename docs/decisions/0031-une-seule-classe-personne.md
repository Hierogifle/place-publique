# 0031 — Une seule classe pour les humains : `personne`

- **Date :** 2026-12-03
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Modifie :** [0027](0027-huit-classes-et-seuils-par-classe.md) (8 classes, seuil S6 par classe de personne)

## Contexte
La pré-annotation de la séance A propose 2 039 points. Parmi eux, 1 278 piétons pour 682 skieurs : le modèle voit rarement les skis des silhouettes lointaines. Corriger la classe de chaque personne aurait été la correction la plus longue, alors que le chiffre qui décide est le total des personnes (S1 à S5). Romuald : on n'a pas le temps, on compte juste combien de personnes sont là.

## Décision (Romuald)
- **`skieur`, `snowboardeur` et `pieton` sont fusionnés en une seule classe : `personne`.**
- **Les autres classes restent :** `voiture`, `camion`, `bus`, `engin_neige`, `animal`. On compte donc 6 classes, toujours dans la fourchette de 2 à 10 demandée par le sujet.

## Conséquences
- **Seuils :** S1 à S5 ne changent pas, ils portaient déjà sur le total des personnes. **S6 (erreur par classe de personne) est supprimé.** S7 (véhicules, engins, animaux) est inchangé.
- **Le changement intervient avant toute mesure de la baseline.** Seule la pré-annotation a tourné, et elle ne sert qu'à préparer la vérité terrain. Le pré-enregistrement des seuils reste donc valable.
- **Dans CVAT (projet FlowView - référence) :**
  - l'étiquette `skieur` est renommée `personne` ;
  - les 1 317 points `snowboardeur` et `pieton` des tâches 1, 3 et 4 sont passés en `personne`, sans perte : 2 118 points dans la tâche 4 avant comme après ;
  - les étiquettes `snowboardeur` et `pieton` sont supprimées.
- **Code :** `flowview.preannotate` produit `personne` pour toute détection `person`. `skis` et `snowboard` ne sont plus détectés. `configs/cvat_labels.json` est à jour.
- **Perdu :** le partage entre pistes et à pied, et l'analyse du biais selon la tenue (veille Q8). Ces deux analyses pourront revenir plus tard si le temps le permet.

## Proposé par l'agent (déduit de la demande, à confirmer)
- **L'attribut `tenue` (ski / ville) est abandonné** : c'est aussi une caractéristique à vérifier personne par personne. Il est retiré de `configs/cvat_labels.json`. Dans CVAT, l'API ne permet pas de le retirer : il reste affiché, mais il n'est plus utilisé.
- **`incertain` et `sur_remontee` sont gardés.** Ils sont décochés par défaut et ne coûtent rien tant qu'on n'y touche pas.
