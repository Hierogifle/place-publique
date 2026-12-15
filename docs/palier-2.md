# Palier 2 · Un service de bout en bout — carnet

**Critère de validation (plan) :** on ajoute une webcam depuis l'interface, puis on obtient une série temporelle d'au moins 48 points. On coupe la source : le système continue, et le trou est visible.

## Lancer
```bash
pip install -r requirements.txt -r requirements-ml.txt
python scripts/replay.py ARC --port 8790        # webcam simulée : les 80 images d'Arcabulle, dans l'ordre
FLOWVIEW_ALLOW_LOCAL=1 python -m app             # http://127.0.0.1:5000 ; la variable autorise la webcam locale du rejeu
```
Dans l'interface, on ajoute la caméra `http://127.0.0.1:8790/cam.jpg` (zones v3 « arcabulle », intervalle de 10 s pour la démo). Pour couper la source : `curl -X POST http://127.0.0.1:8790/off` ; pour la rétablir : `curl -X POST http://127.0.0.1:8790/on`.

## Ce qui est en place (→ [0038](decisions/0038-service-du-palier-2.md))
| Exigence du sujet | Où |
|---|---|
| API d'inférence : image → décompte par classe + image annotée floutée | `POST /api/infer`, `app/inference.py` |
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
