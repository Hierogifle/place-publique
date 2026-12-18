# 0045 — Le service passe à YOLO26s

- **Date :** 2026-12-15
- **Statut :** Acceptée (décision de Romuald) ; seuils, statuts et vérifications appliqués par l'agent
- **Décideurs :** Romuald
- **Suite de :** [0044](0044-comparaison-des-modeles.md) (comparaison des modèles), [0042](0042-zones-v3-marge-et-statut-mesure.md) (statut mesuré des zones), [0041](0041-tuiles-agrandies-et-seuils-par-camera.md) (règle de réglage des seuils)

## Contexte
La comparaison de la fiche 0044 montre que YOLO26s compte mieux que YOLO26n sur la moitié test, et qu'il tient dans le budget sur processeur. YOLO26m compte encore mieux, mais il dépasse ce budget. L'agent a proposé YOLO26s.

## Décision de Romuald
- **« Oui, passe à s » :** le service compte avec YOLO26s, avec les mêmes tuiles de 640 px agrandies deux fois.

## Appliqué par l'agent
- **Poids :** `models/yolo26s.pt` (20 Mo, publication officielle d'Ultralytics), dans `configs/detector.json` et dans le `Dockerfile`, qui les télécharge à la construction.
- **Seuils :** ceux que la règle de la fiche 0041 a choisis pour YOLO26s dans le notebook 03 :
  - Arcabulle 0,20 ;
  - Grizzly 0,15 ;
  - Mont-Blanc 0,15 ;
  - hors des heures d'exploitation 0,25.

  YOLO26n avait 0,15, 0,25, 0,20 et 0,35.
- **Statut des zones remesuré** avec la règle de la fiche 0042 (zones v3.2). La mesure n'était plus un script jetable : elle est maintenant dans le code, `python -m flowview.study status --write`. Contrôle fait avant : ce code redonne pour YOLO26n les mêmes statuts que la fiche 0042, avec les mêmes chiffres à ±1 point près. La seule exception est G2 (biais 0 % au lieu de +5 %, 296 skieurs au lieu de 286), et ce petit écart n'est pas expliqué.
- **Carte de fiabilité** (`configs/reliability_lesarcs.json`) recalculée avec YOLO26s.
- **Notebook 02 inchangé :** il étudie YOLO26n, le service des étapes 1.8 à 1.10. Ses réglages sont maintenant fixés dans `flowview/study.py`, et non plus lus dans `configs/detector.json`. Sans ce changement, le notebook aurait appliqué les seuils de s aux détections de n.
- **Banc d'essai processeur :** les temps sont rangés par modèle (`yolo26n-8`, `yolo26s-8`…), pour qu'une nouvelle mesure n'écrase pas celles de l'ancien modèle.

## Résultats

**Statut des zones**, toutes les images de jour de la séance B, parties annotées, sans la marge :

| Zone | YOLO26n (fiche 0042) | YOLO26s | Erreur médiane | Biais | Retrouvés |
|---|---|---|---:|---:|---:|
| A1 Plateau du sommet | comptée | comptée | 9 % | +10 % | 92 % |
| A2 Télésiège Arcabulle | tendance | tendance | 29 % | −27 % | 63 % |
| **A3 Pistes proches** | comptée | **tendance** | 17 % | **−18 %** | 73 % |
| A4 Pistes moyennes | comptée | comptée | 14 % | −14 % | 70 % |
| G1 Télésiège Grizzly | comptée | comptée | 8 % | +3 % | 95 % |
| G2 Front de neige | comptée | comptée | 10 % | +6 % | 92 % |
| G3 Pente au-dessus de la gare | retirée | retirée | 25 % (1 image ≥ 5) | +212 % | 35 % |
| M1 Replat devant la gare | comptée | comptée | 7 % | −4 % | 89 % |
| M2 Pistes | comptée | comptée | 9 % | 0 % | 83 % |

- **A3 passe en tendance :** son erreur médiane tient (17 % pour 20 % permis), mais YOLO26s y sous-compte de 18 %, au-delà des 15 % permis. Le tableau de bord l'affiche avec un badge « tendance » et, au survol, « sous-compte d'environ 18 % ».
- **A4 tient juste :** biais −14 % pour 15 % permis.
- **A1 et M2 s'améliorent nettement :** l'erreur médiane passe de 14 % à 9 % et de 17 % à 9 %.

**Par caméra, sur la moitié test** (S1 sur les images à au moins 5 personnes, S2 sur celles en dessous) :

| Caméra | S1 n | S1 s | S2 n | S2 s | Images < 5 |
|---|---:|---:|---:|---:|---:|
| Arcabulle | 7,5 % | 5,6 % | 1,00 | 0,50 | 2 |
| Grizzly | 4,7 % | 5,7 % | 1,40 | **0,30** | 10 |
| Mont-Blanc | 12,9 % | 8,0 % | 0,33 | 2,00 | 3 |

- **Le point ouvert de la fiche 0042 se referme :** S2 à Grizzly passe de 1,40, presque à la limite de 1,5, à 0,30.
- **Mont-Blanc à 2,00 sur S2** ne repose que sur 3 images. Sur l'ensemble de la moitié test, S2 vaut 0,67 [0,20 ; 1,20] (fiche 0044).

**Coût sur processeur** (chemin du service, i7-13620H, budget de 300 s par cycle des 3 caméras) :

| Threads | 8 | 4 | 2 | 1 |
|---|---:|---:|---:|---:|
| YOLO26s | 142 s | 173 s | 189 s | **365 s ❌** |
| YOLO26n | 54 s | 62 s | 82 s | 135 s |

- **Le service demande maintenant au moins 2 cœurs.** Sur un seul, il faut relever toutes les 7 minutes au lieu de 5, ou revenir à YOLO26n.
- **Dans le conteneur Docker** (image reconstruite, 2,64 Go), PyTorch n'a pas de CUDA. Une image de Grizzly y est comptée en 30 s, avec le même total que sur l'hôte (88).

## Vérifié par l'agent
- **Chemin du service :** `app.inference.Detector` charge `yolo26s.pt` et les nouveaux seuils depuis la config. Sur une image chargée par caméra, il compte un peu plus que l'évaluation : 395 contre 372 à Arcabulle, 88 contre 69 à Grizzly, 177 contre 169 à Mont-Blanc. L'écart vient de la marge d'une personne, que le service compte et que l'évaluation laisse de côté (fiche 0042).
- **Démo** (`scripts/demo.py --auto`, rejeu d'Arcabulle, dossier de données temporaire) : 12 mesures réussies, la coupure de la source affichée en « pas de donnée », puis la reprise. Le tableau de bord montre A2 et A3 en tendance, avec le biais de chacune au survol.
- **Correctif trouvé en route :** `scripts/demo.py` plantait quand `--data` pointait hors du dépôt, au moment d'afficher le chemin des journaux.
- **Image Docker :** reconstruite sous l'étiquette locale `flowview:yolo26s`, pour ne pas toucher à l'image publiée. Les poids de YOLO26s s'y trouvent bien (10,0 M de paramètres), et les nouveaux seuils sont lus.
- **Tests :** tous passent, dont 3 nouveaux (`tests/test_study.py`) : la règle de statut, l'écriture des statuts ligne par ligne, et la correspondance entre la config et le cache.

## Limites
- **Vérité terrain issue de YOLO26x** (fiche 0036) : elle avantage les gros YOLO26, surtout en précision. Le rappel en dépend moins, et il progresse aussi avec s.
- **Personnes de moins de 10 px :** s en retrouve moins que n (0,29 contre 0,43).
- **Statuts mesurés sur toutes les images de jour de la séance B,** comme dans la fiche 0042, sans moitié test à part : la mesure reste optimiste.
- **Ce que la marge ajoute** (fiche 0042, revue à l'œil des détections ajoutées) n'a pas été refait avec YOLO26s.

## Options écartées
- **YOLO26m :** il compte le mieux, mais un cycle prend 377 s sur processeur pour 300 s de budget.
- **Garder YOLO26n :** c'est le seul modèle qui tient avec de la marge sur 1 ou 2 cœurs. Il reste disponible en remettant ses réglages dans `configs/detector.json`, puis en relançant `python -m flowview.study status --write`.

## Sources
- `configs/detector.json`, `configs/zones_lesarcs.json` (v3.2), `configs/reliability_lesarcs.json`, `Dockerfile`.
- `flowview/study.py` (`zone_status`, `write_status`), `flowview/evaluate.py` (`service_config`), `scripts/cpu_benchmark.py`.
- `notebooks/03_comparaison_modeles.ipynb`, `notes_cpu.md`, fiche 0044.
