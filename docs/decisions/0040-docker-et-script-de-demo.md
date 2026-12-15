# 0040 — Le service en conteneur et la démo en une commande

- **Date :** 2026-12-15
- **Statut :** Acceptée (réglages proposés par l'agent, à valider)
- **Décideurs :** Romuald
- **Complète :** [0038](0038-service-du-palier-2.md)

## Contexte
Le README promettait `docker compose up`. La CD publie une image sur ghcr.io dès qu'un `Dockerfile` existe. Taper la démo à la main devant un jury (deux programmes, une variable, des `curl`) laisse trop de place à l'erreur.

## Décision (Romuald)
« Oui, vas-y » : l'agent fait Docker et un script de démo, pendant que Romuald contrôle les 10 images (fiche 0037).

## Proposé par l'agent (à valider)
- **Une image** `python:3.12-slim` avec PyTorch pour **processeur seul** : 2,6 Go, contre environ 10 Go avec CUDA. Une mesure prend moins de 30 s, ce qui convient à un intervalle de 5 minutes.
- **Poids du modèle :** `yolo26n.pt` est téléchargé à la construction, depuis la publication officielle d'Ultralytics.
- **Exécution :** utilisateur non root, base dans un volume (`/data`), serveur waitress.
- **`docker-compose.yml` :**
  - le service, publié sur 127.0.0.1 seulement ;
  - un profil `demo` qui ajoute la webcam simulée. Les images de référence sont lues depuis `data/reference/images`, montées en lecture seule et jamais copiées dans l'image. `FLOWVIEW_ALLOW_LOCAL=1` est à poser pour la démo.
- **`scripts/demo.py` :**
  - il lance la webcam simulée et le service sur une base vide ;
  - au clavier : c pour couper la source, r pour la rétablir, s pour l'état, q pour quitter ;
  - `--auto` fait toute la répétition seul et dit si le critère du palier 2 est tenu.

## Conséquences
- **CI :** la tâche « docker build » construit désormais vraiment l'image, en quelques minutes.
- **Publication :** l'image sera publiée sur ghcr.io au premier merge dans `main`. Elle ne contient ni image de webcam ni donnée.
- **GPU :** il n'est pas utilisé dans le conteneur. Pour la démo rapide, `scripts/demo.py` en local utilise le GPU s'il existe.
