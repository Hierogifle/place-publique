# 0053 — Une photo n'est comptée qu'une fois, quand la webcam en publie une nouvelle

- **Date :** 2026-12-16
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0051](0051-source-pleine-resolution-du-lecteur.md) (Arcabulle était déjà compté une fois par photo), [0052](0052-image-mal-assemblee-pas-de-donnee.md)

## Contexte
Le service interroge chaque webcam toutes les 5 minutes. Les webcams publient moins souvent : environ toutes les 30 minutes à Grizzly, et Mont-Blanc n'a pas publié de nouvelle photo depuis 14 h 57. Le 16/12, sur 36 mesures de Grizzly, il n'y avait que 6 photos différentes ✅. Chaque photo était recomptée et enregistrée comme une nouvelle mesure.

## Décision de Romuald
« Dès que tu reçois une nouvelle image, tu le calcules. » Une photo se compte une fois, quand elle change.

## Application (par l'agent)
- **L'empreinte de la photo :** chaque fichier reçu a son empreinte SHA-256, gardée avec la mesure (nouvelle colonne `image_sha`, ajoutée d'elle-même aux bases existantes).
- **Même photo que la dernière :** pas de nouvelle mesure. Le service répond « même image », comme pour la source du lecteur d'Arcabulle (fiche 0051). Cela vaut aussi pour une photo rejetée (fiche 0052).
- **Ce qui n'a pas changé :** une caméra muette donne toujours « pas de donnée ». Le rythme d'interrogation reste de 5 minutes, ce qui permet de voir une nouvelle photo au plus 5 minutes après sa publication.
- **Vérifié :**
  - un test, avec deux photos reçues chacune deux fois, donne 2 mesures, pas 4 ; les 89 tests passent ;
  - en direct, à 17 h 50 : Grizzly et Mont-Blanc n'ont pas ajouté de mesure, parce que leur photo était la même ; Arcabulle, qui avait une nouvelle photo, a été compté.
