# 0047 — `architecture.md` : un boîtier par station, un centre commun, la dérive jugée sur une erreur mesurée

- **Date :** 2026-12-16
- **Statut :** Acceptée pour la production en edge (validée par Romuald). Le passage à l'échelle, la dérive et le ré-entraînement restent proposés par l'agent.
- **Décideurs :** Romuald
- **Applique :** l'énoncé, palier 3 : « une architecture scalable (cloud ou edge) et le processus de suivi de dérive », sur le papier ; veille Q4, Q5 et Q6

## Contexte
Le palier 3 exige `architecture.md`. L'énoncé précise qu'il est « inutile de développer cette partie » : il veut une architecture de production et un suivi de la dérive, avec trois signaux nommés (distribution des confiances, taux de détection par heure comparé à l'historique, retour utilisateur) et des déclencheurs de ré-entraînement.

## Décision de Romuald
- Il a demandé le document : « fais architecture.md ».
- **Production en edge, un boîtier par station :** à la question « Tu valides la production en edge (un boîtier par station) ? », il a répondu « Oui, je valide ».

## Proposé par l'agent
- **Décrire d'abord ce qui tourne**, mesures à l'appui : un conteneur, un processus, SQLite, 142 s par cycle de 3 caméras sur 8 threads. Nommer trois limites : un seul processus, aucune mesure de santé, confiances non gardées.
- **Production en edge :** un boîtier par station fait l'inférence ; le centre FlowView ne reçoit que des chiffres. Raisons :
  - les images restent chez la station, cohérent avec la fiche 0046 ;
  - un mini-PC de 4 cœurs suffit d'après la mesure ;
  - le comptage continue en cas de coupure réseau.
- **Passer à l'échelle par étapes :**
  1. séparer `web` (gunicorn derrière Nginx) et `worker` ;
  2. ajouter une mesure de santé ;
  3. mettre une file de tâches devant plusieurs workers d'inférence ;
  4. passer à PostgreSQL avec TimescaleDB ;
  5. ouvrir un centre multi-stations.
- **Dérive :** les signaux indirects déclenchent un recomptage de 20 images, jamais un ré-entraînement. Seule une erreur mesurée (S1 à S5, statut des zones) en déclenche un. C'est la règle de la veille Q6.
- **Ré-entraînement :** le circuit déjà suivi pour passer à YOLO26s (fiche 0045), complété par trois étapes : un essai en ombre de 7 jours, une promotion dans le registre MLflow et un retour arrière par l'image Docker.

## Options écartées
- **Tout dans le cloud :** les images de toutes les stations seraient stockées chez FlowView, et le comptage dépendrait du réseau.
- **File de messages dès maintenant :** trop lourde pour 3 caméras, que le planificateur seul relève en 142 s sur 300 s.

## Vérifié par l'agent
- **Chiffres de calcul :** repris de `notes_cpu.md`. Les capacités par boîtier en sont déduites (temps par caméra rapporté aux 300 s) et marquées 🔎.
- **Faits du code :**
  - 3 essais par relevé ;
  - `coalesce` et `max_instances = 1` ;
  - `restart: unless-stopped` ;
  - verrou sur le détecteur ;
  - waitress à 8 threads ;
  - CI sur `dev` et `main`, publication de l'image depuis `main`.
- **Schémas :** les trois schémas Mermaid s'affichent sans erreur (Mermaid 11, dans le navigateur).

## Sources
- `architecture.md` ; `notes_cpu.md` ; veille Q4, Q5 et Q6 ; fiches 0019, 0041 à 0046.
