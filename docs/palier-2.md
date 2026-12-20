# Palier 2 · Un service de bout en bout — carnet

**Critère de validation (plan) :** on ajoute une webcam depuis l'interface, puis on obtient une série temporelle d'au moins 48 points. On coupe la source : le système continue, et le trou est visible.

## Lancer

**La démo en une commande** (Python local, GPU si disponible) :
```bash
python scripts/demo.py           # webcam simulée + service ; on ajoute la caméra dans la page, puis c / r / s / q au clavier
python scripts/demo.py --auto    # répétition : ajoute la caméra, coupe la source à 30 mesures, rétablit, s'arrête à 50
```
Chaque lancement repart d'une base vide (`data/demo/`, hors Git ; `--keep` pour la garder). L'adresse à saisir dans la page est `http://127.0.0.1:8790/cam.jpg`.

**Avec Docker** (processeur seul, moins de 30 s par mesure) :
```bash
docker compose up                                        # le service seul, http://127.0.0.1:5000
FLOWVIEW_ALLOW_LOCAL=1 docker compose --profile demo up  # avec la webcam simulée, à ajouter comme http://replay:8790/cam.jpg
curl -X POST http://127.0.0.1:8790/off                   # couper la source ; /on pour la rétablir
```
Avec une carte graphique NVIDIA : `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up` (12 fois plus rapide, nécessaire pour le direct, → [notes_cpu.md](../notes_cpu.md)). `FLOWVIEW_LIVECAMS=""` coupe les livecams YouTube.

Le service n'a pas de comptes. Il reste publié sur 127.0.0.1. Avant de l'exposer sur un réseau, posez `FLOWVIEW_PASSWORD` : chaque page le demandera alors (→ [0040](decisions/0040-docker-et-script-de-demo.md)).

**À la main :**
```bash
pip install -r requirements.txt -r requirements-ml.txt
python scripts/replay.py ARC --port 8790
FLOWVIEW_ALLOW_LOCAL=1 python -m app
```

## Ce qui est en place (→ [0038](decisions/0038-service-du-palier-2.md))
| Exigence du sujet | Où |
|---|---|
| API d'inférence : image → décompte par classe + image annotée (sans flou depuis la fiche 0046) | `POST /api/infer`, `app/inference.py` |
| Base SQLite : caméras, mesures, « pas de donnée » | `app/db.py` |
| Planification à intervalle configurable, réessai, UTC | `app/service.py` (APScheduler) |
| Caméra muette = « pas de donnée », jamais zéro | `measure()` ; la base refuse un zéro sur une mesure manquante (test) |
| Front Flask : ajouter une webcam (URL, nom, emplacement, classes) | `/cameras/new` |
| Graphique temporel, dernière image annotée | tableau de bord `/`, Chart.js |
| Règle d'alerte visible | 1,5 × la normale de l'heure et + 5 personnes ; pastille, chiffre et points en balise |
| Script de rejeu | `scripts/replay.py` |
| Tests | `tests/test_app.py` (sans modèle) |

## Carnet
### 2026-12-14 · Démo du critère de validation, avec le vrai modèle ✅
- **Ajout depuis l'interface :** la caméra « Arcabulle (rejeu) » a été ajoutée dans le formulaire (`http://127.0.0.1:8790/cam.jpg`, zones v3 Arcabulle, personnes, 12 s).
- **Série :** 54 mesures, dont **50 réussies** (au moins 48 demandées). YOLO26n par tuiles, environ 7 s par panorama sur le GPU.
- **Coupure de la source** à la 30e mesure (`POST /off`), pendant environ 50 s :
  - 4 mesures « pas de donnée », stockées sans chiffre, chacune après 3 tentatives ;
  - le service a continué ;
  - le trou apparaît en brume sur la journée vue de côté.
  - Source rétablie (`POST /on`) : les mesures reprennent seules.
- **Alerte :** la normale de l'heure apparaît dès qu'il y a 3 mesures à la même heure de prise de vue (19 points en ont une). On compte 4 alertes, par exemple 299 personnes contre 138 d'habitude.
- **Flou :** vérifié sur une image enregistrée, la personne détectée est méconnaissable.
- **Corrigé pendant la démo :**
  - le chemin des images analysées (relatif, donc introuvable par Flask) ;
  - une faille SSRF relevée par une revue automatique (→ [0038](decisions/0038-service-du-palier-2.md), section Sécurité).

### À faire
- La station en 3D (design.md § 9), en dernier.
- Docker (`docker compose up`).
- Une authentification, avant toute exposition sur un réseau (la protection CSRF est faite).
- Le branchement sur une vraie webcam en direct (fiche 0024 : seulement les images chargées par le lecteur officiel).
- La veille Q4.

### 2026-12-15 · Docker et démo en une commande (→ [0040](decisions/0040-docker-et-script-de-demo.md))
- **Image construite et lancée avec `docker compose --profile demo up`** : la caméra du rejeu a été ajoutée, et les 4 premières mesures sont réussies (0, 124, 73 et 153 personnes), identiques au service local. Elle pèse 2,6 Go, avec PyTorch pour processeur seul.
- **Répétition de `scripts/demo.py --auto`, en version courte :** 8 mesures réussies et 3 « pas de donnée » pendant la coupure ; le service, la webcam et la base sont lancés puis arrêtés proprement.
