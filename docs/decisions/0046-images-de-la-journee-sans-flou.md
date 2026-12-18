# 0046 — Les images de la journée sont gardées, sans flou

- **Date :** 2026-12-15
- **Statut :** Acceptée (décisions de Romuald) ; mise en œuvre proposée par l'agent. Remplace le flou côté serveur de la fiche [0038](0038-service-du-palier-2.md).
- **Décideurs :** Romuald
- **Suite de :** [0038](0038-service-du-palier-2.md) (service, flou côté serveur), [0021](0021-webcams-usage-pedagogique-sans-autorisation.md) (garde-fous sur les images), veille Q7 et Q8

## Contexte
En écrivant `conformite.md`, l'agent a relevé deux écarts entre le service et ce qui était annoncé.

1. **Conservation.** Le service gardait une image par mesure, sans limite : environ 860 par jour pour 3 caméras. Le tableau de bord n'en montrait pourtant qu'une par caméra. L'énoncé demande « aucune image stockée ».
2. **Flou.** Seules les personnes **comptées** étaient floutées. Tout le reste restait net :
   - les personnes hors des zones, que le service n'analyse pas ;
   - celles de la zone retirée G3 ;
   - les personnes que le modèle rate, qui peuvent mesurer jusqu'à 72 px de haut sur l'image affichée à Mont-Blanc.

## Décisions de Romuald
- **On garde la journée, sans flou :** « On garde la journée, non floutée, car si une personne doit revenir sur une précédente alors il peut le faire ! »
- **Pas de flou du tout :** « les images doivent être présentées telles quelles sans floutage ! »
- **Le principe :** « On ne floute pas car on part du principe que c'est la station qui a ces images ! et seulement eux les traitent ! » La station est responsable du traitement ; FlowView est son sous-traitant.

- **Démo et soutenance sans flou non plus :** « Non, sans flou ». Le garde-fou 4 de la fiche 0021 est modifié en conséquence.

L'agent avait présenté l'écart avec l'énoncé, la fiche 0038 et la fiche 0021. Romuald a confirmé son choix.

## Proposé par l'agent (appliqué)
- **« La journée » = 24 heures glissantes.** Une image est effacée 24 h après la mesure, pour qu'on ne perde pas la soirée à minuit. Les décomptes restent en base (`purge_images`, à chaque mesure, après chaque appel à `/api/infer` et au démarrage du service).
- **Revoir une image passée :** un clic sur la courbe « La journée vue de côté » affiche l'image de cette mesure, avec son heure et son total. Un lien ramène à la dernière image. Tant qu'on regarde une image passée, la page ne se recharge pas à la mesure suivante.
- **Le flou reste disponible** dans le code (`annotate(..., blur=True)`), sans être utilisé par le service.
- **`conformite.md`** décrit le choix, sa justification et ce qu'il coûte.

## Conséquences
- **Le régime « statistique » de la CNIL ne s'applique plus** : il suppose des images effacées au plus vite, avec des garanties comme le floutage. Le droit d'opposition s'applique, et l'analyse d'impact devient centrale (`conformite.md` §§ 4 et 5).
- **Le tableau de bord doit être fermé** dès qu'il est exposé : il montre des personnes non floutées.
- **La conclusion de la veille Q7** (« floutage avant toute sortie, image floutée unique écrasée à chaque cycle ») ne décrit plus le produit. La veille étant signée par personne, la reprise revient à son auteur.
- **Fiche 0021, garde-fou 4** (« rien de publié sans flou ») : modifié. La démo et la soutenance montrent les images telles quelles. Le reste tient : rien dans Git, rien dans le README ni dans les notebooks, source citée, peu d'images, suppression à la fin du projet.

## Vérifié par l'agent
- **Effacement :** un test crée des images de 25 h et de 23 h. Seules les premières, avec le vieux fichier de l'API, sont effacées, et les décomptes restent (`tests/test_app.py`).
- **Pas de flou par défaut :** un test vérifie que l'image sort nette, et qu'elle est floutée seulement avec `blur=True`.
- **Navigateur** (démo rejouant Mont-Blanc, dossier de données temporaire) :
  - un clic sur un point affiche l'image de cette mesure ;
  - un clic sur une barre « pas de donnée » l'explique ;
  - le lien ramène à la dernière image, et la page se met à jour ensuite.
- **Correctifs trouvés en route :**
  - l'infobulle de la courbe affichait « Pas de donnée : 0 » sur les mesures réussies ;
  - `scripts/demo.py --camera GRZ` ou `MTB` ajoutait la caméra sous le nom « Arcabulle », avec les zones d'Arcabulle.

## Options écartées
- **Dernière image seule, écrasée à chaque mesure :** proposée par l'agent ; on ne peut plus revenir en arrière.
- **Aucune image sur disque :** plus strict ; même défaut.
- **Flouter hors des zones et toutes les détections :** proposé par l'agent ; écarté par Romuald.

## Sources
- `app/service.py` (`purge_images`, `KEEP_IMAGES_S`), `app/db.py`, `app/inference.py` (`annotate`), `app/templates/dashboard.html`, `scripts/demo.py`, `tests/test_app.py`.
- `conformite.md` ; veille Q7 et Q8 ; énoncé (`docs/sujet-recap.md`, « Aucune image stockée »).
