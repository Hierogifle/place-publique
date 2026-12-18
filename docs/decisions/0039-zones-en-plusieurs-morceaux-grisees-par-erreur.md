# 0039 — Des morceaux de zones étaient grisés par erreur : la séance B est comparée sur ce qui a été annoté

- **Date :** 2026-12-14
- **Statut :** Acceptée (correctif proposé par l'agent, à valider)
- **Décideurs :** Romuald
- **Corrige :** la préparation des images de la séance B ([0035](0035-double-comptage-10-images.md), [0036](0036-correction-de-la-seance-b-par-l-agent.md))

## Contexte
L'analyse de la baseline a trouvé un défaut dans `flowview/zones.py`. Pour griser les images à annoter, le script rangeait les polygones dans un dictionnaire indexé par l'identifiant de la zone. Or une zone v3 peut avoir plusieurs morceaux qui portent le même identifiant (fiche 0034). Pour ces zones, seul le dernier morceau restait visible :
- **Arcabulle :** un des deux morceaux d'A4 ;
- **Grizzly :** un morceau de G1 et un morceau de G2, dont le télésiège et son départ ;
- **Mont-Blanc :** non touché.

Personne n'a donc été compté dans ces morceaux pendant la séance B, alors que la mesure, elle, les comptait. Grizzly paraissait surestimé d'environ 22 % : c'était la vérité terrain qui était trouée. La séance A n'est pas touchée : à peine 0,3 % de la surface des zones v3 y était grisée.

## Proposé par l'agent (appliqué, à valider)
- **Sur la séance B,** la vérité terrain et les prédictions sont comparées sur les seuls morceaux visibles pendant l'annotation (`annotated_camera()` dans `flowview/zones.py`). Les chiffres de la vérité terrain ne changent pas : aucun point ne tombait dans les morceaux grisés.
- **Le script garde maintenant tous les morceaux,** pour les prochaines séances. Un test vérifie la fonction qui reproduit l'ancien comportement.
- **Le service du palier 2 compte dans toutes les zones,** avec tous leurs morceaux : c'est le bon comportement en exploitation.

## Option écartée
- **Annoter les morceaux manquants des 216 images :** une nouvelle pré-annotation et une nouvelle revue, impossibles dans le temps qui reste.

## Conséquences
- Pour la séance B, les chiffres par zone d'A4, G1 et G2 portent sur une surface plus petite que la zone v3 complète. Il faut le dire dans le rapport.
- Pour la séance B, l'erreur mesurée à Grizzly passe d'une surestimation apparente d'environ 22 % à un biais nul.
