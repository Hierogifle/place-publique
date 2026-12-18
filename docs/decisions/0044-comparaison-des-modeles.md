# 0044 — Comparaison des modèles : même protocole, mAP, coût sur processeur, MLflow (notebook 03)

- **Date :** 2026-12-15
- **Statut :** Acceptée pour la comparaison (Romuald : « Oui, fais-la ») ; méthode proposée par l'agent ; choix du modèle du service : **YOLO26s**, décidé par Romuald ([0045](0045-service-sur-yolo26s.md))
- **Décideurs :** Romuald
- **Suite de :** [0041](0041-tuiles-agrandies-et-seuils-par-camera.md) (moitié test, règle de réglage des seuils), [0043](0043-statistiques-du-comptage.md) (statistiques)

## Contexte
L'énoncé demande MLflow dès qu'on compare des modèles, et cite le mAP, la précision et le rappel (évaluation, veille Q1 et Q2). Jusqu'ici, les configurations n'étaient comparées que sur S1 à S5, sans intervalle, et seulement avec YOLO26n. Le professeur a aussi demandé un fichier `notes_cpu.md` : faire tourner le projet sans carte graphique, et ce que ça coûte (Romuald a choisi les deux volets).

## Décisions de Romuald
- **Faire la comparaison complète**, avec le mAP et MLflow, et télécharger de nouveaux modèles (« Oui, fais-la »).
- **`notes_cpu.md` couvre l'installation sans GPU et les temps sur processeur** (« Les deux »).

## Proposé par l'agent (appliqué)
- **Modèles ajoutés :** YOLO26s et YOLO26m (même famille, plus gros), RT-DETR-l (autre famille, à transformer). Tous pré-entraînés sur COCO, poids officiels d'Ultralytics, hors de Git.
- **Même protocole pour les 7 configurations :**
  - seuils réglés caméra par caméra sur la moitié de réglage, avec la règle de la fiche 0041 ;
  - jugement sur la moitié test.
- **Mesures :**
  - **comptage :** S1 à S5 avec bootstrap ;
  - **détection :** précision, rappel, F1, **AP50** (avec intervalle) et **AP50-95** au sens de COCO, sur les 75 images de jour de la séance B, codés avec numpy dans `flowview/stats.py` et testés ;
  - **comparaison au service :** Wilcoxon apparié image par image, correction de Holm ;
  - **coût :** temps par image sur carte graphique et sur processeur, nombre de paramètres ; temps du chemin réel du service sur processeur avec 8, 4, 2 et 1 thread (`scripts/cpu_benchmark.py`).
- **MLflow :** un run par configuration dans l'expérience `flowview-comparaison`, base locale `mlflow.db` hors de Git. Chaque run garde ses paramètres, ses mesures et un fichier de chiffres par image, sans aucune image.
- **Correctifs trouvés en route :**
  - la suppression des doublons entre tuiles (`nms`) était quadratique en Python pur (24 s pour 6 000 boîtes) ; elle est vectorisée, avec un test qui vérifie le même résultat que l'ancienne règle ;
  - Ultralytics remet PyTorch à min(8, cœurs − 1) threads en chargeant le modèle : le banc d'essai impose son nombre de threads après ce chargement.

## Résultats (moitié test)

| Configuration | S1 | S2 | S4 | Seuils tenus (IC compris) | Rappel | AP50-95 | Cycle CPU, 8 threads |
|---|---:|---:|---:|---:|---:|---:|---:|
| YOLO26n, image entière 640 / 1 280 | 99 % / 80 % | | | 2 (1) | 0,02 / 0,05 | 0,01 / 0,03 | |
| YOLO26n, tuiles 1 280 | 9,0 % | 1,33 | 10,0 % | 4 (3) | 0,81 | 0,55 | |
| **YOLO26n, tuiles 640 ×2 (service)** | 8,1 % | 1,13 | 9,4 % | 5 (4) | 0,83 | 0,58 | 54 s |
| YOLO26s, tuiles 640 ×2 | 6,2 % | 0,67 | 5,2 % | 5 (4) | 0,85 | 0,70 | 142 s |
| YOLO26m, tuiles 640 ×2 | 5,2 % | 0,40 | 3,1 % | 5 (5) | 0,87 | 0,73 | 377 s |
| RT-DETR-l, tuiles 640 ×2 | 15,6 % | 1,80 | 15,8 % | 4 (2) | 0,77 | 0,60 | |

- **s et m font mieux que le service sur S2 et S4** ; image par image, l'écart médian (environ 1 point) n'est plus démontré après la correction de Holm (p = 0,053).
- **YOLO26m ne tient pas dans le budget** de 300 s par cycle sur processeur. YOLO26s tient (142 s sur 8 threads, 173 s sur 4).
- **RT-DETR-l compte moins bien** que le service (p corrigé 0,002) et coûte le plus cher.
- **Même AP50 (0,79) pour les tuiles de 1 280 px et RT-DETR,** mais une erreur de compte 1,7 fois plus grande pour RT-DETR : le mAP ne suffit pas à choisir un modèle de comptage.

## Limites
- **Vérité terrain issue de YOLO26x** (fiche 0036) : elle favorise les modèles proches de x, surtout sur la précision. Le rappel, mesuré sur des personnes vérifiées une par une, en dépend moins ; il progresse aussi avec s et m.
- **Sous 10 px de haut,** s et m retrouvent moins de personnes que n (0,29 et 0,25 contre 0,43).
- **Chronométrage** sur 6 images et une seule machine (i7-13620H).

## Suite
**Proposé par l'agent :** passer le service à YOLO26s, avec les seuils réglés dans le notebook 03 (Arcabulle 0,20, Grizzly 0,15, Mont-Blanc 0,15, hors exploitation 0,25), puis remesurer le statut des zones (fiche 0042). **Romuald : « Oui, passe à s »** → fiche [0045](0045-service-sur-yolo26s.md).

## Sources
- `notebooks/03_comparaison_modeles.ipynb` (écrit par `scripts/make_compare_notebook.py`), `notes_cpu.md`.
- `flowview/compare.py`, `flowview/stats.py`, `scripts/cpu_benchmark.py`, `tests/test_compare.py`, `tests/test_stats.py`, `tests/test_preannotate.py`.
- COCO, définition des métriques de détection : <https://cocodataset.org/#detection-eval>
