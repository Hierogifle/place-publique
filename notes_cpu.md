# Notes CPU : faire tourner FlowView sans carte graphique

*Version 2 · 2026-12-15 · mesures : `scripts/cpu_benchmark.py` et `python -m flowview.compare timing cpu`, détail dans `notebooks/03_comparaison_modeles.ipynb` (fiche 0044). Le service compte avec YOLO26s depuis la fiche 0045.*

FlowView est fait pour tourner **sur un processeur seul** : c'est le cas dans l'image Docker par défaut, et c'est ce que demande le guide du projet (PyTorch en version CPU, modèle léger). La carte graphique sert au direct (§ 5), au développement et aux évaluations.

## 1. Installer et lancer sans GPU

**Avec Docker (recommandé).** Rien à régler : le `Dockerfile` installe PyTorch pour processeur seul.
```bash
docker compose up          # FlowView sur http://127.0.0.1:5000
```
- L'image pèse **2,64 Go** (mesuré avec YOLO26s ; 2,62 Go avec YOLO26n). Le PyTorch par défaut embarque en plus les bibliothèques CUDA, soit plusieurs Go inutiles sans carte graphique et une CI plus lente (image de 12,4 Go, voir § 5).
- Les poids `yolo26s.pt` (20 Mo) sont téléchargés une fois, à la construction de l'image, depuis la publication officielle d'Ultralytics.
- **Vérifié dans le conteneur ✅ :** PyTorch n'y voit pas de CUDA, et une image de Grizzly y est comptée en 30 s (88 personnes, le même total que sur l'hôte).

**Sans Docker, dans un environnement Python.** Installer d'abord PyTorch pour processeur, puis le reste :
```bash
python -m venv .venv && . .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt -r requirements-ml.txt
python -m app                                          # le service, sur http://127.0.0.1:5000
```
- **Pourquoi cet ordre :** `pip install ultralytics` tire sinon le PyTorch par défaut, avec CUDA (plusieurs Go inutiles sur une machine sans carte graphique).
- **Quel matériel est utilisé :** le service ne fixe pas de matériel (`device=None` dans `app/inference.py`), donc Ultralytics prend la carte graphique si PyTorch en voit une, le processeur sinon. Aucun réglage à changer.
- **Les tests unitaires** (`pytest -q`) n'ont besoin ni de modèle ni de carte graphique : c'est ce que fait la CI.

## 2. Ce que coûte une mesure sur processeur

**Conditions de mesure ✅**
- **Machine :** portable avec un Intel Core i7-13620H (10 cœurs, 16 threads), PyTorch 2.11, Ultralytics 8.4.215, carte graphique masquée (`CUDA_VISIBLE_DEVICES=""`).
- **Code :** le chemin réel du service (`app.inference`, réglages de `configs/detector.json`), chronométré par `scripts/cpu_benchmark.py`.
- **Images :** 6 images de jour de la moitié test, la plus chargée et une médiane par caméra. Le modèle est chargé et chauffé avant le chronomètre.
- **Une mesure** = une image entière : découpe en tuiles de 640 px, chaque tuile agrandie à 1 280 px, seulement les tuiles qui touchent une zone ou sa marge, puis comptage par zone.

**YOLO26s, le modèle du service depuis la fiche 0045 ✅**

| Threads | Arcabulle (233 tuiles) | Grizzly (85) | Mont-Blanc (99) | Cycle des 3 caméras | Part des 5 min |
|---:|---:|---:|---:|---:|---:|
| 8 | 79,6 s | 28,6 s | 33,5 s | **142 s** | 47 % |
| 4 | 96,5 s | 35,2 s | 41,4 s | **173 s** | 58 % |
| 2 | 105,8 s | 38,3 s | 45,2 s | **189 s** | 63 % |
| 1 | 203,8 s | 74,2 s | 86,7 s | **365 s** | 122 % ❌ |

- **Le service demande au moins 2 cœurs.** Sur un seul, un cycle des 3 caméras dépasse les 5 minutes de 22 %. Il faut alors relever moins souvent (toutes les 7 minutes suffit) ou revenir à YOLO26n (§ 4).
- **De 2 à 8 threads, on ne gagne que 25 %** : la même partie du travail reste sur un seul cœur.

**YOLO26n, le modèle du service jusqu'à la fiche 0045 ✅**

| Threads | Arcabulle (233 tuiles) | Grizzly (85) | Mont-Blanc (99) | Cycle des 3 caméras | Part des 5 min |
|---:|---:|---:|---:|---:|---:|
| 8 | 30,1 s | 11,0 s | 12,7 s | **54 s** | 18 % |
| 4 | 34,7 s | 12,9 s | 15,0 s | **62 s** | 21 % |
| 2 | 45,7 s | 16,7 s | 19,6 s | **82 s** | 27 % |
| 1 | 75,4 s | 27,6 s | 31,9 s | **135 s** | 45 % |

- **Le budget :** chaque caméra est relevée toutes les 5 minutes (300 s, réglage par défaut). Un cycle doit donc tenir en 300 s.
- **YOLO26n tient même sur un seul cœur**, avec plus de la moitié du budget libre.
- **Le temps suit le nombre de tuiles,** donc la taille des zones à surveiller : Arcabulle, une image de 18 543 × 3 953 px (73 Mpx) avec quatre zones étendues, coûte presque trois fois Grizzly.
- **Passer de 4 à 8 threads ne gagne que 14 %.** Une partie du travail ne se répartit pas sur plusieurs cœurs : découpe, agrandissement, suppression des doublons.

**Les autres modèles, sur le même chemin, 8 threads ✅**

| Modèle | Paramètres | Cycle des 3 caméras | Tient en 5 min ? |
|---|---:|---:|---|
| YOLO26n | 2,6 M | 54 s | ✅ |
| YOLO26s (service) | 10,0 M | 142 s (189 s avec 2 threads, 365 s avec 1) | ✅ dès 2 threads |
| YOLO26m | 21,9 M | 377 s | ❌ |

- **RT-DETR-l** n'a été chronométré que dans l'évaluation, qui passe les tuiles par paquets : 221 s par image, contre 23 s pour YOLO26n dans les mêmes conditions. Il compte aussi moins bien (notebook 03), donc il n'est pas candidat.
- **Avec la carte graphique** (RTX 5060 Laptop), dans l'évaluation : 4,4 s par image pour YOLO26n, 8,8 s pour s, 14,5 s pour m.

## 3. Ce que ça change pour le choix du modèle

Le notebook 03 compare les modèles sur la moitié test (fiche 0044) :

| Modèle | S1 | S2 | S4 | Cycle CPU, 8 threads |
|---|---:|---:|---:|---:|
| YOLO26n | 8,1 % | 1,13 | 9,4 % | 54 s |
| YOLO26s (service) | 6,2 % | 0,67 | 5,2 % | 142 s |
| YOLO26m | 5,2 % | 0,40 | 3,1 % | 377 s |

- **YOLO26m compte le mieux, mais ne tient pas sur processeur** avec trois caméras toutes les 5 minutes.
- **YOLO26s est le meilleur compromis qui tient :** il laisse 53 % du budget libre sur 8 threads, 42 % sur 4 et 37 % sur 2. Sur un seul cœur, il ne tient pas.
- **YOLO26n reste le seul qui tient sur un seul cœur**, ou avec beaucoup plus de caméras.
- **Romuald a choisi YOLO26s (fiche 0045).** Ses seuils viennent du notebook 03, et le statut des zones a été remesuré : A3 passe en tendance.

## 4. Les leviers si une machine est trop lente

| Levier | Gain attendu | Ce qu'il coûte |
|---|---|---|
| Relever moins souvent (`interval_s`, par caméra) | proportionnel : 10 min au lieu de 5 double le budget | moins de points sur les courbes |
| Réduire les zones surveillées | proportionnel au nombre de tuiles | des zones en moins |
| Revenir à YOLO26n (`configs/detector.json`, puis `python -m flowview.study status --write`) | cycle divisé par 2,6 (54 s au lieu de 142 s sur 8 threads) | S2 et S4 moins bons, statut des zones à remesurer |
| Donner plus de cœurs au conteneur | 14 % de 4 à 8 threads (mesuré) | faible au-delà de 4 |
| Exporter le modèle en ONNX ou OpenVINO | **non mesuré ici** : à chronométrer avec `scripts/cpu_benchmark.py` avant de l'adopter | une étape de build et un test de non-régression des comptes |

**Deux pièges repérés pendant les mesures ✅**
- **Ultralytics impose son nombre de threads.** Quand il charge le modèle sur processeur, il remet PyTorch à min(8, nombre de cœurs − 1) threads, quel que soit le réglage fait avant. Pour en imposer un autre, il faut appeler `torch.set_num_threads` après le premier passage du modèle (c'est ce que fait `scripts/cpu_benchmark.py`).
- **Un conteneur Docker voit tous les cœurs de l'hôte** sauf si on le limite (`cpus:` dans `docker-compose.yml`). Sous Windows, Docker tourne dans une machine virtuelle WSL 2. Mesuré sur cette machine ✅ : le conteneur voit les 16 threads de l'hôte, et PyTorch y tourne sur 8.

**Pour refaire les mesures**
```bash
python scripts/cpu_benchmark.py 8 4 2 1                            # modèle du service (YOLO26s)
python scripts/cpu_benchmark.py --weights models/yolo26n.pt 8 4    # un autre modèle
python -m flowview.compare timing cpu                              # toutes les configurations du notebook 03
```
Les résultats vont dans `data/reference/baseline/` (hors de Git). Il faut les images du jeu de référence, qui ne sont pas dans le dépôt (fiche 0021).

## 5. Dans Docker avec une carte graphique

Le processeur suffit pour les relevés toutes les 5 minutes, pas pour le direct. Avec une carte NVIDIA :
```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up
```
`docker-compose.gpu.yml` construit la même image avec PyTorch pour CUDA 12.8 et donne la carte au conteneur. Il faut Docker Desktop avec WSL 2 (Windows) ou le NVIDIA Container Toolkit (Linux). L'image n'est pas publiée : elle pèse 12,4 Go, contre 2,62 Go.

**Mesuré le 19/12/2026 dans le même conteneur ✅** (RTX 5060 Laptop, Core i7-13620H, rien d'autre sur la carte, YOLO26s, les 6 images du § 2)

| | Processeur | Carte graphique | Gain |
|---|---:|---:|---:|
| Arcabulle, une mesure | 79 s | 6,4 s | 12 fois |
| Grizzly | 27 s | 2,2 s | 12 fois |
| Mont-Blanc | 33 s | 2,7 s | 12 fois |
| Direct, une image 1080p | 434 ms | 32 ms | 14 fois |

- **Le nombre de personnes est le même** sur les 6 images, avec ou sans carte.
- **Le service complet, vu à l'écran :** 21 images analysées par seconde et 0,1 s de retard, avec une seule vidéo (un fichier de 60 images à 25 images par seconde, rejoué en boucle). Plusieurs directs à la fois : 🔎 non mesuré dans Docker.
- **Si un autre calcul occupe la carte** (un entraînement par exemple), le direct est tombé à 2,7 images par seconde et 2,7 s de retard : ne rien lancer d'autre pendant une démo.
