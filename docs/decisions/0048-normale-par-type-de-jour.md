# 0048 — La normale compare un jour à des jours du même type : semaine, week-end et fériés, vacances scolaires

- **Date :** 2026-12-16
- **Statut :** Acceptée (le besoin vient de Romuald) ; découpage et règles proposés par l'agent
- **Décideurs :** Romuald
- **Applique :** [point d'avancement](../point-avancement.md), priorité 2, point 1 (« une normale par type de journée »)

## Contexte
La normale était la médiane des mesures précédentes à la même heure, tous jours confondus (fiche 0038). Un dimanche de vacances était donc comparé à un mardi hors vacances, alors qu'une station se remplit quand les gens sont libres. L'alerte (1,5 fois la normale et au moins 5 personnes de plus) partait à tort les jours chargés, et se taisait les jours creux.

## Décision de Romuald
- Le besoin : « là c'est un dimanche, le jour férié, on s'attend à tant de personnes. Voilà combien on a de personnes aujourd'hui, on compare et on affiche une alerte ou non. »
- Puis : « et les vacances scolaires n'oublie pas ! »
- Puis : « tu mets un sorte d'écart type proprement » : une fourchette autour de la normale.

## Proposé par l'agent (appliqué)
- **Trois types de jour :**

  | Type | Règle |
  |---|---|
  | `vacances` | Au moins un groupe est en vacances scolaires (zones A, B, C, Belgique, Pays-Bas, Angleterre), week-ends compris |
  | `repos` | Samedi, dimanche ou jour férié, hors vacances scolaires |
  | `semaine` | Les autres jours |

- **Toutes les zones comptent, pas seulement la zone A.** Les Arcs sont dans l'académie de Grenoble, en zone A 🔎 (non lu dans la source, qui ne donne pas les académies). Mais les skieurs viennent de toute la France, et les vacances d'hiver sont décalées par zone sur quatre semaines. Le tableau de bord affiche les zones en vacances.
- **Les clientèles étrangères comptent aussi :** Belgique francophone, Flandre, Pays-Bas (trois régions) et Angleterre. Le tableau de bord les nomme, par exemple « Vacances scolaires : zones A et C, Pays-Bas et Angleterre ». 🔎 Ce choix suppose que ces clientèles pèsent aux Arcs ; il n'a pas été mesuré.
- **Jours fériés :** les 11 jours fériés de métropole (Code du travail, art. L3133-1). Pâques est calculé, ainsi que le lundi de Pâques, l'Ascension et le lundi de Pentecôte.
- **Vacances scolaires :** `configs/vacances_scolaires.json`, 33 périodes, dates lues le 2026-12-16 dans les sources officielles (liste plus bas).

  | Groupe | Années |
  |---|---|
  | France, zones A, B, C | 2025-2026 et 2026-2027 |
  | Flandre | 2025-2026 et 2026-2027 |
  | Belgique francophone, Pays-Bas, Angleterre | 2026-2027 seulement |

  Manquent : la Toussaint (station fermée), les vacances de printemps néerlandaises et l'année 2025-2026 pour la Belgique francophone, les Pays-Bas et l'Angleterre. Pour l'Angleterre, les dates sont celles du Surrey, chaque comté fixant les siennes 🔎.
- **La normale et sa fourchette :**
  - on prend, dans les jours passés du même type, les mesures à moins de 30 minutes de l'heure de la mesure ;
  - une mesure pèse d'autant plus qu'elle est proche de cette heure (poids tricube), et chaque jour pèse autant que les autres, quel que soit son nombre de mesures ;
  - la normale est la médiane pondérée ; la fourchette va du 10e au 90e centile pondéré, soit « 8 jours sur 10 » ;
  - il faut au moins 3 jours passés distincts ; le jour en cours n'entre pas dans sa propre normale.

  Une simple médiane à l'heure exacte variait d'un créneau à l'autre ; la fenêtre de 30 minutes la lisse. Un écart-type aurait supposé des comptes symétriques autour de la normale ; les centiles n'en supposent rien.
- **Démarrage à froid :** s'il y a moins de 3 jours du même type, la normale reprend tous les jours, comme avant. Le tableau de bord dit alors qu'il n'a « pas encore assez » de jours de ce type.
- **Affichage :**
  - une ligne en tête dit le type de jour, les groupes en vacances et le jour férié, puis à quoi on compare : « Comparé aux autres jours de vacances scolaires, à la même heure » ;
  - sous « D'habitude à cette heure », la fourchette : « entre 15 et 23, 8 jours sur 10 (20 jours connus) » ;
  - sur la courbe, la normale en pointillés et la fourchette en bande claire.
- **La règle d'alerte ne change pas :** au moins 1,5 fois la normale et au moins 5 personnes de plus.

## Options écartées
- **Zone A seule :** elle ignore les vacances d'hiver des zones B et C, qui remplissent aussi la station.
- **Un type par jour de la semaine** (lundi, mardi…) : il faudrait 7 fois plus d'historique avant d'avoir une normale.
- **Un écart-type :** il suppose des comptes symétriques, alors qu'un jour chargé peut dépasser la normale bien plus qu'un jour creux ne peut descendre sous elle.
- **Des créneaux fixes d'un quart d'heure :** une mesure à 10 h 14 et une à 10 h 16 tomberaient dans deux créneaux ; la fenêtre glissante évite cette coupure.

## Vérifié par l'agent
- **Tests (77 au total après cette fiche) :**
  - date de Pâques en 2025, 2026 et 2027 ;
  - 11 jours fériés ;
  - zones en vacances, à la frontière de chaque période ;
  - un dimanche comparé à des jours de repos, un lundi à des jours de semaine ;
  - repli sur tous les jours ;
  - libellé et zones affichés au tableau de bord ;
  - groupes étrangers nommés, fourchette lissée et centiles pondérés.
- **Fourchette au navigateur,** sur un historique simulé de 28 jours : « 18, entre 15 et 23, 8 jours sur 10 (20 jours connus) » ; la bande est visible et l'alerte passe au-dessus. Réponse de l'API en 0,1 s pour 60 mesures.
- **Démo de Mont-Blanc :** les images rejouées du 22 au 30/12 sont classées « vacances, zones A, B, C », et le 25/12 porte « Noël ».

## Sources
- Données ouvertes de l'Éducation nationale, calendrier scolaire : <https://data.education.gouv.fr/explore/dataset/fr-en-calendrier-scolaire/>
- Belgique francophone : <https://www.enseignement.be/calendrier-scolaire>
- Flandre : <https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties>
- Pays-Bas : <https://www.rijksoverheid.nl/themas/onderwijs/schoolvakanties/overzicht-schoolvakanties-per-schooljaar/overzicht-schoolvakanties-2026-2027>
- Angleterre (Surrey) : <https://www.surreycc.gov.uk/schools-and-learning/schools/term-dates>
- Code du travail, art. L3133-1 (jours fériés).
- `app/service.py` (`day_kind`, `school_holidays`, `who_is_off`, `public_holidays`, `usual`, `weighted_quantiles`, `series`), `app/templates/dashboard.html`, `tests/test_app.py`.
