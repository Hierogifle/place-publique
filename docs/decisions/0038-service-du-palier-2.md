# 0038 — Service du palier 2 : une application Flask, une base SQLite, une règle d'alerte

- **Date :** 2026-12-14
- **Statut :** Acceptée (l'architecture, la règle d'alerte et les réglages marqués « proposé par l'agent » restent à valider) ; flou côté serveur remplacé par [0046](0046-images-de-la-journee-sans-flou.md)
- **Décideurs :** Romuald
- **Applique :** le palier 2 du [plan](../plan.md) et [design.md](../../.agents/design.md) § 4

## Contexte
Le palier 1 a sa vérité terrain (240 images). Le sujet demande un service de bout en bout :
- une API d'inférence ;
- une base SQLite ;
- une planification à intervalle configurable ;
- une caméra muette affichée « pas de donnée », jamais zéro ;
- un front Flask pour ajouter une webcam et suivre les courbes ;
- une règle d'alerte ;
- un script de rejeu.

## Décision (Romuald)
« Demain faut que la partie 1 et presque 2 soit fini. » Le service est construit tout de suite, en parallèle de la baseline.

## Proposé par l'agent (à valider)
- **Un seul processus Python** (`python -m app`) : Flask sert le front et l'API, et APScheduler lance les mesures en arrière-plan, avec une tâche par caméra active. Plus simple à montrer et à déployer que deux services.
- **Base** `data/app/flowview.sqlite`, hors Git :
  - deux tables, `cameras` et `measures` ;
  - une mesure `no_data` n'a **aucun** chiffre ; la base refuse un zéro sur une mesure manquante ;
  - les heures sont en UTC ;
  - l'heure de prise de vue est gardée quand la source la donne (en-tête `X-Capture-Time`).
- **Réessai :** 3 tentatives à 2 s d'écart, puis une mesure `no_data`. La caméra est réinterrogée à l'intervalle suivant.
- **Inférence :** YOLO26n par tuiles de 1 280 px (la baseline montre que l'image entière réduite ne voit presque personne). Une détection compte dans la zone v3 de ses pieds.
- **Confidentialité :** chaque personne détectée est floutée **côté serveur**, avant que l'image soit enregistrée ou affichée. Aucune image non floutée ne sort du module d'inférence.
- **Normale de l'heure :** la médiane des mesures précédentes prises à la même heure locale. Elle est « à venir » tant qu'il y a moins de 3 mesures pour cette heure.
- **Alerte :** au moins 1,5 fois la normale **et** au moins 5 personnes de plus. Ainsi, 3 personnes au lieu de 1 ne déclenchent jamais d'alerte.
- **Rejeu** (`scripts/replay.py`) :
  - il sert les images de référence d'une caméra comme une webcam locale (127.0.0.1), une image par requête, dans l'ordre des prises de vue, avec leur heure ;
  - `POST /off` coupe la source et `POST /on` la rétablit : c'est la coupure de la démo.
- **Front :** il suit l'ordre de l'écran validé (design.md § 4.1), sauf la station en 3D, gardée pour la fin.
  - l'image analysée ;
  - les faits : le chiffre, la normale, la phrase du gardien ;
  - la journée vue de côté (Chart.js), avec les trous en brume ;
  - la bande des caméras ;
  - le carnet trié : alertes, puis caméras muettes.

## Conséquences
- **Inférence lente sur processeur seul :** il faut environ 6 s par panorama sur le GPU de développement. Un intervalle de 5 minutes laisse de la marge pour 3 caméras.
- **Normale apprise sur l'historique :** en démonstration, elle se construit avec le rejeu, qui couvre plusieurs heures de la journée.
- **Pas de Docker pour l'instant :** le lancement se fait avec `python -m app`. Le `docker compose up` promis par le README reste à faire.

## Sécurité (ajout du 14/12, après un relevé automatique)
- **Adresses refusées par défaut :** le serveur interroge les adresses saisies dans le formulaire. Sans garde-fou, quelqu'un pourrait lui faire atteindre le réseau interne (SSRF). Le service refuse donc, au formulaire **et à chaque interrogation** :
  - tout ce qui n'est pas http(s) ;
  - les noms qui résolvent vers une adresse locale, privée, de lien local ou réservée.
- **Redirections et taille :** les redirections ne sont pas suivies, et une image ne peut pas dépasser 60 Mo.
- **Connexion à l'adresse vérifiée** (ajout après un second relevé) : le service se connecte à l'adresse IP qu'il vient de vérifier, et le certificat HTTPS reste contrôlé sur le nom. Un nom de domaine ne peut donc pas changer d'adresse entre la vérification et la connexion (rebinding DNS). Aucun proxy n'est utilisé.
- **CSRF :** un envoi de formulaire venu d'un autre site est refusé (en-têtes `Sec-Fetch-Site` et `Origin`).
- **Rejeu local :** il n'est possible qu'avec `FLOWVIEW_ALLOW_LOCAL=1`, à poser explicitement pour la démo.
- **Limite restante :** le service écoute seulement sur 127.0.0.1 et n'a pas d'authentification. Il faudra en ajouter une avant toute exposition sur un réseau.
