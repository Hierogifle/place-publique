"""Write notebooks/05_reglages_et_entrainement.ipynb (step 3 of the box work: Optuna, training, the one judgement).
Nothing is trained nor judged again here: the notebook reads what the modules recorded in data/reference/baseline
(Optuna studies, training curves, judgement of 19/12/2026). Re-run: python scripts/make_training_notebook.py, then
execute the notebook."""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
TEXT = {
"INTRO": """# 05 · Régler, entraîner, juger : le modèle à 3 classes

Le carnet 04 a montré où le service se trompe : il rate surtout les petites silhouettes lointaines. Deux leviers
possibles, essayés dans cet ordre :

1. **Régler sans entraîner** : les réglages d'emploi du modèle (seuils, tuiles, fusion des doublons), cherchés par
   *Optuna*, un outil qui choisit chaque nouvel essai d'après le résultat des précédents.
2. **Entraîner** : YOLO26s continue d'apprendre sur nos images (*fine-tuning*), avec deux classes en plus que le jeu
   de données COCO n'a pas : la **dameuse** et la **motoneige**.

Puis **un seul jugement** sur les images de test, jamais vues avant.

Ce carnet ne relance ni entraînement ni jugement : il lit les résultats enregistrés par les modules `flowview`. Aucune
image de webcam n'est affichée (dépôt public).""",

"A_TITLE": """## 1 · Régler sans entraîner

**Ce qu'on a fait.** 400 essais Optuna environ, sur les 131 images de réglage seulement. Chaque essai fixe une structure
de tuiles (taille, recouvrement, *TTA* : le modèle relit aussi des copies retournées de l'image), un seuil par caméra, un
seuil hors exploitation et l'IoU de fusion des doublons.

**Ce qu'on minimise :** chaque critère S1 à S5 divisé par sa limite, puis la moyenne, avec une pénalité dès qu'une limite
est dépassée. 0 = parfait, 1 = toutes les limites atteintes.""",

"A_READ": """**Ce que ça a donné.** Sur les images de réglage, l'objectif passe de 0,38 (service) à 0,11. Mais Optuna a
passé presque tous ses essais sur une seule structure : ce tableau dit laquelle il a trouvée bonne, **il ne classe pas les
structures entre elles** (2 à 8 essais pour les autres, ce n'est pas assez).

Un gain sur les images qui ont servi au réglage ne prouve rien. La réponse est dans la partie 4, sur le test.""",

"B_TITLE": """## 2 · Les images d'entraînement

**Personnes :** les 131 images de réglage, coupées en entraînement et validation. Les 109 images de test ne sont jamais
découpées ni montrées au modèle.

**Engins :** trouvés dans l'archive des webcams (saison 2025-2026), vérifiés à l'œil. Un même jour n'est jamais dans deux
parties. Les motoneiges étant rares, 200 photos publiques d'Open Images s'ajoutent, **à l'entraînement seulement**.""",

"B_READ": """**Donc** le test des engins est petit, surtout pour la motoneige. On donnera des **comptes** (« 3 sur 8 »), pas des
pourcentages seuls. SnowPark domine les deux classes : le résultat sera aussi lu caméra par caméra.

*Les rectangles ont été tracés et contrôlés par l'agent, pas encore relus par une deuxième personne.*""",

"C_TITLE": """## 3 · Entraîner

### Chercher les réglages de l'entraînement

10 essais Optuna de 6 passages, sur 30 % des tuiles d'entraînement, jugés au mAP50-95 des tuiles de validation. Un essai nettement en
retard est arrêté avant la fin.

- **optimiseur** (SGD ou AdamW) : la règle qui corrige le modèle après chaque erreur ;
- **lr0**, le pas d'apprentissage : l'ampleur de chaque correction ;
- **freeze** : 10 = les dix premières couches, qui savent déjà voir des formes, ne bougent plus ;
- **mosaic, scale, hsv_v** : des variations d'images (collage, taille, luminosité) pour ne pas apprendre par cœur.""",

"C_READ": """**Ce que ça a donné.** Les petits pas gagnent : le modèle d'origine connaît déjà les personnes, un grand pas lui fait
oublier ce qu'il sait. Le meilleur essai avance très doucement (0,00005) et garde les dix premières couches.

**Deux pièges trouvés en route**, qui faisaient tomber le modèle *sous* son niveau de départ :
- nommer la classe « personne » au lieu du « person » de COCO effaçait ce que le modèle savait d'elle (0,43 au lieu de
  0,68) → on garde les 80 noms de COCO et on ajoute les nôtres à la suite ;
- l'échauffement par défaut d'Ultralytics commence par des corrections énormes sur une partie du modèle (0,56 au lieu de
  0,64 après un passage) → supprimé.""",

"D_TITLE": """### L'entraînement final, avec et sans les engins

Mêmes réglages, 15 passages, toutes les tuiles : d'abord les personnes seules, puis les 3 classes. Pour comparer, les trois
modèles sont mesurés par le même calcul, sur les mêmes tuiles de validation.""",

"D_READ": """**Ce que ça a donné.** L'entraînement apporte un vrai gain sur les personnes (0,676 → 0,745), et **ajouter les engins
ne le gâche presque pas** (0,740). L'erreur sur la validation baisse avec celle de l'entraînement puis se stabilise : pas de
signe de *surapprentissage* (le moment où le modèle récite ses images au lieu de généraliser).

**Donc** un seul modèle fait tout, et c'est lui qu'on juge.""",

"E_TITLE": """## 4 · Le jugement, une seule fois : les personnes

109 images de test, quatre candidats fixés **avant** de voir un seul résultat :
- **service** : le modèle d'origine, les réglages actuels ;
- **réglé** : le modèle d'origine, les réglages trouvés en partie 1 ;
- **réglé-val** : le modèle d'origine, ses seuils cherchés sur les 33 images de validation ;
- **entraîné** : notre modèle à 3 classes, ses seuils cherchés de la même façon sur les mêmes 33 images.

« Entraîné » contre « réglé-val » isole l'effet de l'entraînement : seul le modèle change.""",

"E_READ": """**Ce que ça a donné.**
- **Régler sans entraîner ne fait pas mieux compter de façon démontrable** : le grand avantage vu en partie 1 ne se
  retrouve pas sur le test. Seul gain net : plus aucune détection en trop hors exploitation (S5).
- **Le modèle entraîné détecte mieux** : 88 % des personnes trouvées contre 83 % pour le service.
- **D'où vient ce gain ?** Pour moitié des seuils (« réglé-val », même modèle d'origine : 85 %), pour moitié de
  l'entraînement. Le mAP50-95, qui ne dépend pas du seuil choisi, isole l'entraînement : 0,692 → 0,729.
- Les 5 seuils de comptage sont tenus par les quatre.""",

"F_READ": """**Le gain est le plus fort là où il manquait** : sous 10 px de haut, 26 % → 45 % de personnes trouvées. Mais pour les
silhouettes de moins de 20 px, c'est surtout l'effet de **seuils mieux choisis** (courbe « réglé-val », sans entraînement).
L'entraînement, lui, aide surtout au-dessus de 20 px. Plus d'une personne sur deux sous 10 px reste ratée.""",

"G_READ": """**Le comptage, lui, ne change pas de façon démontrable.** Le *test de Wilcoxon* compare les deux modèles image par
image ; une valeur p au-dessus de 0,05 veut dire que l'écart peut venir du hasard. C'est le cas partout ici
(de justesse pour « réglé » avec la vérité complétée : 0,051).

Le biais s'inverse : le service oubliait un peu de monde, le modèle entraîné en compte un peu trop. Une partie de ce
« trop » vient de la vérité terrain, qui oublie des gens (carnet 04) : avec la vérité complétée, son excédent tombe de 6,8 à
2,4 personnes par image de jour et son erreur moyenne devient plus faible que celle du service.""",

"H_TITLE": """## 5 · Le jugement, une seule fois : les engins

Sur des panoramas entiers, comme dans le service. Un engin est **trouvé** si un rectangle de sa classe le recouvre à 50 %
(IoU) ; tout autre rectangle est une **fausse alerte**. Les seuils et le choix des tuiles viennent de la validation seule.""",

"H_READ": """**Ce que ça a donné.** Quand le modèle annonce un engin, il a presque toujours raison. **Mais il en rate la
moitié**, et plus encore pour les motoneiges.

**Le compte brut donnait 9 fausses alertes de dameuse.** Regardées une par une : 8 sont de vraies dameuses que l'annotation
avait oubliées, 1 est une motoneige prise pour une dameuse. Les 8 ne comptent ni pour ni contre le modèle : elles ne sont pas
ajoutées aux engins trouvés, parce qu'on ignore combien d'autres manquent.""",

"I_READ": """**Où il échoue.** Contre l'intuition, sur les engins **les plus proches** : au-delà de 500 px de large, 1 sur 8
est trouvé, contre 13 sur 23 en dessous. Ce constat est venu après le jugement, sur 8 engins de peu d'endroits (dont une même
dameuse rouge vue trois fois à Arpette et trois motoneiges au pied de SnowPark) : c'est une piste, pas une preuve. Les autres
ratés, vus à l'œil : des dameuses éblouies par leurs phares ou de nuit, ou cachées par un toit.

**Décision (Romuald, 19 et 20/12) : la classe motoneige est gardée**, avec sa limite écrite. Elle n'a donné aucune fausse
alerte, et elle n'apparaît que lorsqu'elle est vue.""",

"CONCLUSION": """## Ce qu'on retient

| On a fait | Ça a donné | Donc |
|---|---|---|
| Régler sans entraîner (Optuna) | net sur les images de réglage, rien de démontré sur le test | un réglage ne remplace pas l'entraînement |
| Entraîner sur nos personnes | 0,676 → 0,745 en validation | nos images apportent ce que COCO n'a pas |
| Ajouter dameuse et motoneige | personnes : 0,740, presque inchangé | un seul modèle pour les 3 classes |
| Juger une seule fois sur le test | personnes 83 % → 88 % ; dameuses 11 sur 23 ; motoneiges 3 sur 8 | le modèle est branché dans le service |

**Ce qu'on ne peut pas dire :**
- que le **comptage** est meilleur : la différence n'est pas démontrée ;
- que FlowView **surveille** les engins : il en rate au moins la moitié. C'est une information, pas une sécurité ;
- que ça marche **ailleurs** : une seule station, une seule saison ;
- que ça marche sur la **vidéo** : non mesuré, les livecams gardent le modèle d'origine.

**Le test a servi.** Pour juger un prochain modèle, il faudra de nouvelles images. Pistes : relire les annotations à deux,
ajouter des engins proches, de nuit et éblouis, et des motoneiges prises par nos propres webcams.""",
}

SETUP = """import os, sys, json, pickle, warnings
warnings.filterwarnings("ignore", message="IProgress not found")     # its text shows a path of this computer
from pathlib import Path
if Path.cwd().name == "notebooks":
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
import optuna
from flowview import engine_eval as ee, engine_set as es, final_eval as fe, finetune as ft, rect_study as rs
from flowview import train_set as ts, tune_usage as tu

optuna.logging.set_verbosity(optuna.logging.ERROR)
pd.set_option("display.precision", 3)
INK, MUTED, GRID = "#2a2420", "#6b625a", "#e3ded5"
BLUE, ORANGE, GREY = "#1f4e79", "#d08a4f", "#b9b1a6"
plt.rcParams.update({"figure.dpi": 110, "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
NAMES = {"service": "service", "réglé": "réglé", "réglé-val": "réglé-val", "affiné": "entraîné (3 classes)"}
judged = pickle.loads(fe.OUT.read_bytes())          # our own file, written by flowview.final_eval on 19/12/2026
print("jugement enregistré :", ", ".join(NAMES[k] for k in judged["candidats"]))"""

cells = [
md(TEXT["INTRO"]),
code(SETUP),

md(TEXT["A_TITLE"]),
code("""study = optuna.load_study(study_name="usage-yolo26s", storage=tu.STUDY)
trials = pd.DataFrame([{"structure": t.params["structure"], "objectif": t.value} for t in study.get_trials()])
print(len(trials), "essais | service :", round(study.trials[0].value, 3), "| meilleur :", round(study.best_value, 3))
tab = trials.groupby("structure")["objectif"].agg(essais="count", meilleur="min").sort_values("meilleur")
tab.index = [s.replace("/no", "").replace("/tta", " avec TTA").replace("/", " px, recouvrement ") for s in tab.index]
tab"""),
code("""best = tu.setting_of(study.best_params)
rows = {"tuile": lambda s: f"{s['tile']} px", "recouvrement": lambda s: s["overlap"], "IoU de fusion": lambda s: round(s["nms_iou"], 2),
        "seuil Arcabulle": lambda s: round(s["conf"]["ARC"], 2), "seuil Grizzly": lambda s: round(s["conf"]["GRZ"], 2),
        "seuil Mont-Blanc": lambda s: round(s["conf"]["MTB"], 2), "seuil hors exploitation": lambda s: round(s["conf_off"], 2)}
pd.DataFrame({"service": {k: f(tu.SERVICE) for k, f in rows.items()}, "trouvé par Optuna": {k: f(best) for k, f in rows.items()}})"""),
md(TEXT["A_READ"]),

md(TEXT["B_TITLE"]),
code("""parts = {"train": "entraînement", "val": "validation", "test": "test"}
persons, days = read(ts.SPLIT), read(es.ROOT / "split.json")
photos = read(es.ROOT / "openimages.json")
boxes = pd.DataFrame([{"part": days[es.camera_day(w["file"])[1]], "caméra": es.camera_day(w["file"])[0], "classe": b["label"]}
                      for w in es.load() for b in w["boxes"]]
                     # machines found in the images of the person set
                     + [{"part": p, "caméra": es.CAMERAS[f[:3]], "classe": b["label"]}
                        for f, found in read(es.ROOT / "person_images.json").items() for b in found for p in parts if f in persons[p]])
machines = boxes[boxes["classe"] != "personne"]
count = machines.groupby(["part", "classe"]).size().unstack(fill_value=0)
public = sum(b["label"] == "motoneige" for p in photos for b in p["boxes"])
pd.DataFrame({parts[p]: {"images « personnes »": len(persons[p]), "jours avec engin": sum(v == p for v in days.values()),
                         "dameuses (nos webcams)": count.loc[p, "dameuse"], "motoneiges (nos webcams)": count.loc[p, "motoneige"],
                         "motoneiges (photos publiques)": public if p == "train" else 0} for p in parts}).T"""),
code("""machines.groupby(["classe", "caméra"]).size().unstack(fill_value=0)"""),
md(TEXT["B_READ"]),

md(TEXT["C_TITLE"]),
code("""hp = optuna.load_study(study_name=ft.STUDY_NAME, storage=ft.STUDY)
state = {"COMPLETE": "terminé", "PRUNED": "arrêté avant la fin"}
pd.DataFrame([{"essai": t.number, **{k: (f"{v:.5f}" if k == "lr0" else round(v, 2) if isinstance(v, float) else v) for k, v in t.params.items()},
               "mAP50-95": t.value, "fin": state[t.state.name]} for t in hp.get_trials()]
             ).set_index("essai").sort_values("mAP50-95", ascending=False)"""),
code("""fig, ax = plt.subplots(figsize=(7, 3.4))
base = read(ft.RUNS / "same_val.json")["COCO"]["mAP50-95"]
for t in hp.get_trials():
    ax.scatter(t.params["lr0"], t.value, s=55, color=BLUE if t.params["optimizer"] == "AdamW" else ORANGE,
               marker="o" if t.state.name == "COMPLETE" else "x")
ax.axhline(base, color=MUTED, lw=1, ls="--")
ax.text(1.1e-2, base + .01, "modèle d'origine", ha="right", va="bottom", color=MUTED, fontsize=9)
for label, c in (("AdamW", BLUE), ("SGD", ORANGE)):
    ax.scatter([], [], color=c, label=label)
ax.scatter([], [], color=MUTED, marker="x", label="arrêté avant la fin")
ax.set_xscale("log"); ax.set_ylim(0, .8); ax.legend(loc="lower left", fontsize=9)
ax.set_xlabel("pas d'apprentissage lr0 (échelle log)"); ax.set_ylabel("mAP50-95 (validation)")
ax.set_title("Un grand pas fait oublier ce que le modèle savait")
plt.show()"""),
md(TEXT["C_READ"]),

md(TEXT["D_TITLE"]),
code("""pv = read(ft.RUNS / "engines_person_val.json")
pd.DataFrame({"YOLO26s d'origine (COCO)": read(ft.RUNS / "same_val.json")["COCO"], "entraîné, personnes seules": pv["personnes seules"],
              "entraîné, 3 classes": pv["3 classes"]}).T.rename_axis("personnes, tuiles de validation")"""),
code("""cur = pd.read_csv(ft.RUNS / "engines" / "results.csv").rename(columns=str.strip)
fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
for a, (k, name) in zip(axes, (("box_loss", "placement des rectangles"), ("cls_loss", "choix de la classe"))):
    a.plot(cur["epoch"], cur[f"train/{k}"], color=GREY, marker="o", ms=4, label="entraînement")
    a.plot(cur["epoch"], cur[f"val/{k}"], color=BLUE, marker="o", ms=4, label="validation")
    a.set_title(f"Erreur : {name}"); a.set_xlabel("passage sur les images"); a.set_ylim(0)
axes[0].legend()
plt.tight_layout(); plt.show()
best_epoch = cur.loc[cur["metrics/mAP50-95(B)"].idxmax()]
print(f"modèle gardé : passage {int(best_epoch['epoch'])} sur {len(cur)}, mAP50-95 moyen des 3 classes {best_epoch['metrics/mAP50-95(B)']:.3f}")"""),
md(TEXT["D_READ"]),

md(TEXT["E_TITLE"]),
code("""off, full = fe.table(judged["résultats"]["officielle"]), fe.table(judged["résultats"]["complétée"])
pct = lambda v: f"{100 * v:.1f} %"
show = lambda t: pd.DataFrame({NAMES[n]: {"personnes trouvées (rappel)": pct(r["rappel"]), "rectangles justes (précision)": pct(r["précision"]),
                               "F1 [IC 95 %]": f"{r['F1']:.3f} [{r['F1 IC'][0]:.3f} ; {r['F1 IC'][1]:.3f}]", "mAP50-95": f"{r['mAP50-95']:.3f}",
                               "S1": pct(r["S1"]), "S2": f"{r['S2']:.2f}", "S3": pct(r["S3"]), "S4": pct(r["S4"]), "S5": f"{r['S5']:.2f}",
                               "seuils tenus": f"{r['seuils tenus']} / 5"} for n, r in t.iterrows()})
show(off)"""),
md(TEXT["E_READ"]),
code("""fig, ax = plt.subplots(figsize=(7, 3.4))
for n, c in (("service", GREY), ("réglé-val", ORANGE), ("affiné", BLUE)):
    bh = pd.DataFrame(judged["résultats"]["officielle"][n]["det"]["par hauteur"])
    ax.plot(bh["hauteur"], 100 * bh["rappel"], marker="o", color=c, label=NAMES[n])
    for x, v in enumerate(bh["rappel"] if n != "réglé-val" else []):
        ax.annotate(f"{100 * v:.0f}", (x, 100 * v), xytext=(0, 7 if n == "affiné" else -15), textcoords="offset points",
                    ha="center", fontsize=9, color=INK if n == "affiné" else MUTED)
ax.set_ylim(0, 105); ax.set_ylabel("personnes trouvées (%)"); ax.set_xlabel("hauteur de la personne dans l'image")
ax.set_title("Les personnes les plus lointaines progressent le plus"); ax.legend(loc="lower right")
plt.show()"""),
md(TEXT["F_READ"]),
code("""pairs = [{"vérité": truth, "comparaison": " − ".join(NAMES[x] for x in pair.split(" − ")), "images": kind, "écart": r["écart (a − b)"],
          "p (Wilcoxon)": r["p (Wilcoxon)"]} for truth, res in judged["paires"].items() for pair, kinds in res.items() for kind, r in kinds.items()]
display(pd.DataFrame(pairs).set_index(["vérité", "comparaison", "images"]))
pd.DataFrame({(truth, k): {NAMES[n]: t.loc[n, c] for n in t.index} for truth, t in (("officielle", off), ("complétée", full))
              for k, c in (("erreur moyenne", "MAE (jour)"), ("biais", "biais (jour)"))}).astype(float).round(1)"""),
md(TEXT["G_READ"]),

md(TEXT["H_TITLE"]),
code("""choice = read(ee.CHOICE)
val, test, raw = (read(ee.CACHE / f"{f}_report.json") if f != "brut" else read(ee.CACHE / "test_report_brut.json") for f in ("val", "test", "brut"))
print("choix sur la validation :", choice["choix"])
pd.DataFrame({c: {"seuil": test["classes"][c]["seuil"],
                  f"validation ({val['images']} images)": f"{val['classes'][c]['trouvés']} sur {val['classes'][c]['engins']}, {val['classes'][c]['fausses alertes']} fausse alerte",
                  f"TEST ({test['images']} images)": f"{test['classes'][c]['trouvés']} sur {test['classes'][c]['engins']}, {test['classes'][c]['fausses alertes']} fausse alerte",
                  "test, fausses alertes avant relecture": raw["classes"][c]["fausses alertes"]} for c in test["classes"]}).T"""),
md(TEXT["H_READ"]),
code("""eng = pd.DataFrame(test["engins"]).assign(trouvé=lambda d: d["score"].notna())
rng = np.random.default_rng(0)
fig, ax = plt.subplots(figsize=(8, 2.6))
for y, c in enumerate(("motoneige", "dameuse")):
    for ok, col, mk in ((True, BLUE, "o"), (False, ORANGE, "x")):
        e = eng[(eng["classe"] == c) & (eng["trouvé"] == ok)]
        ax.scatter(e["largeur"], y + rng.uniform(-.16, .16, len(e)), color=col, marker=mk, s=45, label=("trouvé" if ok else "raté") if y else None)
ax.set_yticks([0, 1], ["motoneige", "dameuse"]); ax.set_ylim(-.5, 1.5); ax.set_xlim(0)
ax.set_xlabel("largeur de l'engin dans l'image (px)"); ax.set_title("Chaque engin du test"); ax.legend(loc="center right", fontsize=9)
plt.show()
eng["caméra"] = eng["camera"] + eng["endroit"].map({"pied": " (pied du park)"}).fillna("")
display(eng.groupby(["classe", "caméra"])["trouvé"].agg(trouvés="sum", engins="count"))
eng.groupby(np.where(eng["largeur"] > 500, "plus de 500 px de large", "500 px ou moins"))["trouvé"].agg(trouvés="sum", engins="count")"""),
md(TEXT["I_READ"]),

code("""# one MLflow run per candidate and one for the machines; never twice for the same judgement
import mlflow
mlflow.set_tracking_uri("sqlite:///mlflow.db")
exp = mlflow.set_experiment(rs.EXPERIMENT)
if mlflow.search_runs([exp.experiment_id], "tags.carnet = '05'").empty:
    tags = {"carnet": "05", "vérité": "officielle"}
    rs.log_runs({NAMES[k]: v for k, v in judged["résultats"]["officielle"].items()}, step="3c", tags=tags,
                params={NAMES[k]: {"poids": w, "tuile": s["tile"], "recouvrement": s["overlap"], "IoU de fusion": s["nms_iou"]}
                        for k, (w, s) in judged["candidats"].items()})
    with mlflow.start_run(run_name="engins (3 classes)"):
        mlflow.set_tags(tags | {"étape": "3c"})
        mlflow.log_params(hp.best_params | {"passages": len(cur), "tuiles des engins": choice["choix"]}
                          | {f"seuil {c}": v["seuil"] for c, v in test["classes"].items()})
        mlflow.log_metrics({f"{c} {k}": test["classes"][c][k] for c in test["classes"] for k in ("engins", "trouvés", "fausses alertes", "F1")})
runs = mlflow.search_runs([exp.experiment_id], "tags.carnet = '05'")
print(len(runs), "runs dans l'expérience MLflow « " + rs.EXPERIMENT + " » :", ", ".join(sorted(runs["tags.mlflow.runName"])))"""),
md(TEXT["CONCLUSION"]),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, "notebooks/05_reglages_et_entrainement.ipynb")
print("written")
