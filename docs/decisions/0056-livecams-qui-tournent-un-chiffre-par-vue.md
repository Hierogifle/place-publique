# 0056 — Livecams qui tournent : le suivi suit la caméra, et chaque vue garde son chiffre, sans jamais l'additionner

- **Date :** 2026-12-17
- **Statut :** Acceptée
- **Décideurs :** Romuald
- **Suite de :** [0054](0054-livecams-youtube-en-direct.md) (livecams en direct, garde de mouvement), [0049](0049-suivi-des-personnes-sur-video.md) (suivi des personnes)

## Contexte
Les deux livecams ne sont pas fixes (fiche 0054). Vagère balaie, Arc 2000 passe d'une vue à l'autre. Elles reviennent régulièrement sur les mêmes vues. Jusqu'ici, le chiffre affiché était « les personnes dans l'image montrée ». Il ne disait ni où elles étaient, ni combien il y en avait sur tout le tour.

## Décision de Romuald
Enregistrer les livecams « pendant un long moment » et chercher la répétition dans ce qu'elles filment : « de là à là c'est plutôt le village, de là à là c'est l'entrée de la station ». Le but est d'avoir des données sur des endroits précis.

Il fixe aussi la règle de comptage, et faire le suivi pendant que la caméra tourne : « si elle voit 6 personnes, elle va retourner, revenir, recalculer 6 personnes. Il ne faut pas faire 6 plus 6… la 6e peut être venue à cet endroit-là, et du coup ça fait 5 d'un côté, une de plus de l'autre côté. »

## Application (par l'agent)
- **Le suivi suit la caméra :**
  - le décalage de l'image d'une analyse à l'autre est mesuré par corrélation de phase (la garde de la fiche 0054), et chaque suivi glisse d'autant ;
  - une coupure nette (autre vue d'un coup) efface les suivis.
  - Test sur une scène qui défile de 60 px par image puis s'arrête : 1 numéro pour 1 personne avec la correction, 11 numéros sans.
- **Un chiffre par vue :**
  - à chaque arrêt de la caméra, l'image est comparée aux vues connues ; si elle n'en ressemble à aucune, c'est une nouvelle vue ;
  - pendant l'arrêt, le chiffre de la vue est la médiane des personnes vues ;
  - **un retour sur la vue remplace son chiffre, il ne s'y ajoute jamais** ;
  - les personnes sur tout le tour sont la somme des vues vues depuis moins de 15 min, chaque vue une fois. Une vue non revue depuis 15 min ne compte plus.
  - Test : 6 au village ; puis 5 au village et 1 à l'entrée ; total 6, pas 18.
- **Reconnaître une vue :** une petite copie de l'image (96 × 54 px, en gris, prise en logarithme). Deux copies se ressemblent quand leurs contrastes locaux et leurs contours concordent, avec un jeu de 15 % pour une vue qui revient de quelques pixels à côté.
- **Mesuré sur l'enregistrement :** 40 min par livecam, la nuit du 16/12, 21 arrêts à Vagère et 24 à Arc 2000. Chaque arrêt a été étiqueté à l'œil sur ses images.
  - **Vagère :** 7 vues, revenant dans un ordre qui varie.
  - **Arc 2000 :** 4 vues.

  | Copie comparée | Vagère : même vue, au plus bas / autres vues, au plus haut | Arc 2000 : même vue / autres vues | Place d'Arc 2000 avant / après l'extinction de minuit |
  |---|---|---|---|
  | Gris seul | 0,93 / 0,83 | 0,89 / 0,86 | non mesuré |
  | Gris × contours | 0,79 / 0,56 | 0,57 / 0,42 | 0,27 ❌ |
  | **Contraste local × contours, en logarithme** (retenu) | **0,65 / 0,50** | **0,30 / 0,21** | **0,74** ✅ |

  - Le gris seul confond, la nuit, deux pentes enneigées : une bande blanche sous un ciel noir.
  - Le gris × contours prenait la place, éclairage éteint à minuit, pour une nouvelle vue.
  - **Seuil par livecam,** à mi-chemin : 0,58 pour Vagère, 0,25 pour Arc 2000 (`view_match` dans `app/live.py`). À ce seuil, en rejouant les arrêts dans l'ordre, 0 paire d'arrêts mal regroupée sur chacune ✅. Les plages sans erreur : 0,55 à 0,65 pour Vagère, 0,20 à 0,25 pour Arc 2000.
  - `scripts/view_calibration.py` refait cette mesure sur un nouvel enregistrement. Les images restent hors de Git.
- **Les vues nommées, et regroupées pour répondre à « village ou entrée de la station » :**
  - **Vagère, Village :** résidences du front de neige, route du village, résidences côté sapins.
  - **Vagère, Remontée et pistes :** gare du télésiège de la Vagère, piste et pylônes côté chalet en pierre, front de neige côté pylône, bas de piste.
  - **Arc 2000, Village :** place d'Arc 2000, panneau côté résidences.
  - **Arc 2000, Pistes :** piste côté lampadaires, bas de piste avec panneau et mur.
  - Les noms viennent de l'agent, d'après les images ; Romuald peut les changer 🔎.
  - Le carnet des vues est gardé dans le dossier de données (`views/<livecam>.npz`), hors de Git, et relu au redémarrage.
- **Une vue sous un autre éclairage :**
  - Vers minuit, la gare du télésiège s'est éteinte et la route du village a changé d'éclairage. Le service en a fait 2 nouvelles vues sans nom.
  - Une vue peut donc avoir plusieurs aspects (allumée, éteinte, et plus tard le jour). `--merge` rattache une nouvelle vue à une vue connue ; c'est fait par une personne qui les a reconnues, pas deviné.
  - Après le rattachement : 17 arrêts de Vagère, tous reconnus parmi ses 7 vues nommées ✅.
  - À Arc 2000, une 5e vue reste sans nom. Elle n'a pas été vue pendant les 40 min d'enregistrement 🔎.
- **Vérifié en direct, le 17/12 vers 0 h 30 :**
  - Arc 2000 compte « Village : 3, Pistes : 1 ». Les 3 personnes de la place sont réelles, vérifié sur l'image analysée.
  - La page « En direct » montre le tableau « Par vue » et les groupes, et le panneau de la station 3D les reprend.
  - Chaque arrêt est enregistré en base (table `live_stops` : vue, début, fin, personnes), et chaque minute garde le total du tour (`present`).
  - 103 tests passent.

## Options écartées
- **Additionner les personnes vues pendant le tour :** compte 6 + 6 quand la caméra revient. C'est exactement ce que Romuald refuse.
- **Retrouver la vue par la position de la caméra :** la caméra ne donne pas sa position. Additionner les décalages mesurés dérive, et la mesure ne tient pas pendant les mouvements rapides.
- **Rattacher seul une nouvelle vue à une vue connue :** une vraie nouvelle vue serait alors rangée sous un mauvais nom. Un rattachement fait par une personne est sûr.

## Conséquences
- **Une extinction ou un allumage peut compter une vue deux fois,** au plus 15 min, tant que personne n'a rattaché le nouvel aspect. La nuit, il n'y a presque personne, mais le cas existe.
- **Reste à mesurer de jour :**
  - le seuil et les noms tiennent la nuit ; de jour, la lumière, les ombres et la foule changent les images 🔎 ;
  - il faut un enregistrement de jour, étiqueté, puis ses aspects ajoutés aux vues ;
  - l'écart à Arc 2000 est étroit (0,30 contre 0,21).
- **Une vue qui balaie** (Vagère entre deux arrêts) n'est comptée qu'à l'arrêt. Les personnes vues pendant le mouvement ne s'ajoutent à aucune vue.
