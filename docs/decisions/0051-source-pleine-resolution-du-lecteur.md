# 0051 — En direct, Arcabulle se mesure sur l'image pleine résolution que le lecteur officiel affiche

- **Date :** 2026-12-16
- **Statut :** Appliquée par l'agent, à valider par Romuald (le besoin est le sien : « montre-moi que ça fonctionne en temps réel »)
- **Décideurs :** Romuald
- **Suite de :** [0024](0024-collecte-scriptee-adresses-du-lecteur.md) (adresses chargées par le lecteur officiel), [0045](0045-service-sur-yolo26s.md) (service sur YOLO26s)

## Contexte
Les seuils S1 à S5 ont été mesurés sur les images d'archive (Arcabulle 18 543 × 3 953 px). En direct, le service lisait l'image publique de chaque webcam, qui ne fait que 600 px de haut. Personne n'avait mesuré si le comptage tenait à cette taille ([sources.md](../sources.md) le signalait comme « à mesurer »).

## Mesure (16/12, moitié test, réglages du service)
Chaque image de référence est réduite à 600 px de haut, puis passe dans la même chaîne que le service.

| Caméra | S1 archive | S1 à 600 px | S3 archive | S3 à 600 px | Taille de l'image en direct |
|---|---:|---:|---:|---:|---|
| Arcabulle | 5,6 % | **74 %** | −2,3 % | **−71 %** | 6,6 fois plus petite |
| Grizzly | 5,7 % | 8,0 % | +1,5 % | +1,3 % | 4 fois plus petite |
| Mont-Blanc | 8,0 % | 10,9 % | −1,8 % | −6,3 % | 3 fois plus petite |

- Sur les trois caméras ensemble, à 600 px : S1 18,8 %, S2 0,93, S4 22 % et S5 0,17 sont tenus ; **S3 (−29 %) ne l'est pas.** Régler à nouveau les seuils pour 600 px ne corrige pas S3 (−27 %).
- **Contrôle sur l'image du jour :** à 15 h 02 (heure de Paris), le service comptait 49 personnes sur l'image de 600 px d'Arcabulle, et **176** sur l'image pleine résolution de 14 h 22. Le rapport (−72 %) rejoint le biais mesuré. Les boîtes ont été vérifiées à l'œil : ce sont des skieurs.

## Ce que fait le lecteur officiel (vu le 16/12 dans le navigateur, accès normal)
La page `app.webcam-hd.com/lesarcs/<caméra>` demande l'heure de sa dernière image (`/api/webcam/<a>/<b>/last-update`), puis affiche cette image **en pleine résolution** depuis son archive (`archives/<b>/mega/<date>/<a>-<heure>.jpg`). La petite image de 600 px est une vignette.
- **Arcabulle :** pleine résolution, avec environ 40 min de retard sur l'heure réelle.
- **Grizzly :** pleine résolution, 22 919 × 4 523 px, avec 25 min de retard.
- **Mont-Blanc :** l'archive s'est arrêtée au 20/11/2026. Il ne reste que l'image de 600 px.

## Décision (appliquée par l'agent)
- **Arcabulle passe sur la source du lecteur.** L'adresse de la caméra est celle de « last-update ». Le service lit l'heure, puis l'image pleine résolution correspondante, soit deux requêtes, les mêmes que celles du lecteur. Il ne télécharge ni ne recompte une image déjà comptée (`same_image`).
- **Grizzly et Mont-Blanc restent sur l'image de 600 px.** C'est mesuré comme suffisant (S1 de 8 % et 11 %), et l'image est plus fraîche (10 min).
- **Code :** `resolve()` dans `app/service.py`, avec un test (`tests/test_app.py`). 85 tests passent.

## Options écartées
- **Garder 600 px partout :** à Arcabulle, c'est un sous-comptage de 71 %, contraire au seuil S3.
- **Tuiles plus petites et plus agrandies sur l'image de 600 px** (Arcabulle, moitié test, seuil réglé sur la moitié de réglage) : tuiles de 320 px agrandies 4 fois, S1 33 % et S3 −26 % ; tuiles de 160 px agrandies 8 fois, S1 37 % et S3 −40 %. Mieux que 74 %, toujours hors seuil, et le seuil retenu (0,05) est au bord de la grille : l'information manque dans l'image.

## Conséquences
- **Fraîcheur :** un chiffre d'Arcabulle a environ 40 min de retard au lieu de 10. Le service enregistre l'heure de prise de vue (`captured_utc`), pas seulement l'heure de lecture.
- **Garde-fous de la fiche 0024 :** seules les images que le lecteur affiche lui-même sont lues, sans énumération, à une requête toutes les 5 min au plus par caméra. Le changement porte sur l'**usage** : ce n'est plus une collecte figée, c'est le service en continu. **C'est à valider par Romuald.**
- **Grizzly :** l'image du lecteur (22 919 × 4 523 px) n'a pas le format des images de référence (12 000 × 2 441). Les zones, mises à l'échelle, peuvent être décalées d'environ 3 % en largeur. C'est déjà le cas sur l'image de 600 px, qui a le même format.
- **Mont-Blanc :** l'image de 600 px du 16/12 semblait contenir deux copies du panorama, l'une au-dessus de l'autre. C'est un défaut de la source, à surveiller.

## Sources
- `scratchpad/live_resolution.py` (agent, hors du dépôt) ; détections en cache dans `data/reference/baseline/yolo26s-live600.json` (hors de Git).
- Base du service en direct : `data/app/station/flowview.sqlite` (hors de Git), mesures n° 6 et 11.
