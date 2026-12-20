"""Write notebooks/04_rectangles_et_metriques.ipynb (steps 1 and 2 of the box work). Re-run:
python -m flowview.detect_raw models/yolo26x.pt (the new YOLO26x pass), python -m flowview.boxes build,
then python scripts/make_rect_notebook.py and execute the notebook."""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
TEXT = {
"INTRO": """# 04 · Des points aux rectangles, et deux familles de métriques

Jusqu'ici, la vérité terrain était **un point par personne** (cliqué au milieu du corps) et nous ne mesurions que le
**comptage** (S1 à S5, fiche 0026). Ce carnet fait deux choses :

1. **Étape 1 : un rectangle par personne déjà pointée.** Un *rectangle* (ou boîte englobante) est le cadre le plus
   petit qui contient la personne ; c'est ce qu'un détecteur produit et ce qu'il faut pour l'*entraîner*.
2. **Étape 2 : mesurer aussi la détection**, pas seulement le comptage, pour les configurations déjà comparées au
   carnet 03, sur la même moitié test.

Le fil : *on a fait ça → ça a donné ça → donc on fait ça*. Aucune image de webcam n'est affichée ici (dépôt public) :
les planches de contrôle sont dans `data/reference/boxes/planches/`, hors Git.""",

"S1_TITLE": """## Étape 1 · Un rectangle pour chaque point

**Ce qu'on a fait.** Une *pré-annotation* (le modèle propose, l'humain vérifie) avec le plus gros modèle, YOLO26x, par
tuiles de 640 px agrandies ×2. Chaque point est ensuite *apparié* à un rectangle : un rectangle ne peut servir qu'à un
point, il doit contenir le point (marge de 15 %), et parmi les choix possibles on prend l'appariement qui minimise la
distance totale point–centre du rectangle (*algorithme hongrois* : il cherche la meilleure affectation globale au lieu
de servir chaque point l'un après l'autre).

Ordre des sources : séance B garde le rectangle avec lequel l'agent avait corrigé ses points (passe 1, tuiles 1 280, ou
passe 2, tuiles 640 ×2) ; séance A (points cliqués à la main) prend d'abord la pré-annotation v2, puis la nouvelle
passe 640 ×2 ; un point resté sans rectangle reçoit un rectangle **estimé** (taille médiane de ses 5 voisins les plus
proches) et marqué comme tel.""",

"S1_SOURCES": """**Ce que ça a donné.** 18 181 rectangles pour 18 181 points (18 173 personnes, dans le tableau, et 8 animaux) : 16 198 viennent de la passe 1 280, 1 837 de la passe
640 ×2 et 140 sont estimés (moins de 1 %). Six rectangles partiels de la séance B (une moitié de skieur) ont été
remplacés par le rectangle 640 ×2 qui les couvre.

**Contrôle demandé :** compté par image et par zone, le nombre de rectangles doit retomber exactement sur le nombre de
points. On compte deux fois : avec la zone du point (ce que dit `ground_truth.csv`), puis avec les pieds du rectangle
lui-même.""",

"S1_COUNTS": """**Ce que ça a donné.** 0 écart sur toutes les cases image × zone : les rectangles retombent sur les points.
Rangés par leurs propres pieds, une poignée de rectangles changent de zone (tableau ci-dessus) : ce sont des
personnes à cheval sur une frontière, dont le point et le bas du rectangle ne tombent pas du même côté. On garde la
zone du point, qui est celle de la vérité terrain ; l'écart est connu et chiffré.

### Les cas litigieux, vus à l'œil

Deux sortes de désaccord entre le modèle et les points :
- **point sans rectangle** (140) : un rectangle a été estimé ; tous ont été regardés ;
- **rectangle sans point** : un rectangle YOLO26x confiant (score ≥ 0,4), dans une zone annotée, que rien n'explique
  (aucun point dedans, recouvrement faible avec tous les rectangles vrais). Ceux de score ≥ 0,6 ont tous été
  regardés ; parmi ceux de 0,4 à 0,6, un tirage au hasard de 96, pour estimer la part de vraies personnes.""",

"S1_REVIEW": """**Ce que ça a donné — et c'est la découverte du carnet.**
- Les 140 rectangles estimés sont justes à 136 (4 douteux).
- Les rectangles sans point sont **presque toujours de vraies personnes** : 733 sur 773 au-dessus de 0,6, et environ
  76 sur 96 (≈ 80 %) entre 0,4 et 0,6. On estime donc qu'environ **1 300 personnes manquent** à la vérité terrain
  (≈ 7 %), surtout dans les foules d'ARC-A1.
- Cause trouvée dans la séance B : la passe 2 écartait tout candidat proche d'un point de la passe 1, *même d'un point
  supprimé*, donc le voisin d'un skieur déjà trouvé n'était jamais proposé.

**Donc :** la vérité terrain officielle **n'est pas modifiée** (c'est une décision pour Romuald). Les 809 ajouts vus
(733 + 76) sont rangés à part, en « ajout proposé (revue) », et l'étape 2 est refaite avec cette vérité complétée en
*test de sensibilité* : si le classement des modèles ne change pas, la conclusion ne dépend pas de ce défaut.

Hauteur des personnes, utile pour la suite :""",

"S1_SAMPLE": """**Donc** il faut mesurer la détection *par taille* : la moitié des personnes font moins de 58 px de haut, et une sur
trois moins de 40 px, une taille où les détecteurs peinent (mesuré à l'étape 2).

### Export et contrôle par Romuald

- `data/reference/boxes/boxes.json` : le fichier maître (un enregistrement par personne : rectangle, point, zone,
  origine du rectangle, incertain ou non) ;
- `yolo/labels/*.txt` et `yolo/classes.txt` : le *format YOLO* (une ligne par objet : classe, centre x, centre y,
  largeur, hauteur, en fraction de l'image) ;
- `coco.json` : le *format COCO* (une liste d'images et une liste d'annotations en pixels, avec nos attributs).
- Les classes sont une liste qu'on ne fait qu'**allonger** (`personne`, puis `animal`…) : une nouvelle classe reçoit
  le numéro suivant, aucun ancien numéro ne bouge.

Échantillon pour le contrôle à l'œil : 2 images de jour par caméra × 20 rectangles tirés au hasard (graine fixe),
planches `planches/echantillon_01..03.jpg`.""",

"S2_TITLE": """## Étape 2 · Compter et détecter : deux familles de métriques

**Comptage (inchangé, fiche 0026)** : S1 erreur relative médiane (images à 5 personnes ou plus), S2 erreur absolue
moyenne (images à moins de 5), S3 biais relatif moyen, S4 erreur relative médiane en affluence haute, S5 détections en
trop par image hors exploitation. Les seuils de
confiance sont réglés sur la moitié de réglage, jugés une seule fois sur la moitié test (fiche 0041).

**Détection (nouveau)**, sur les images de jour de la moitié test :
- **IoU** (*intersection over union*) : l'aire commune de deux rectangles divisée par l'aire de leur union ;
  1 = superposés, 0 = disjoints. Une détection « trouve » une personne si leur IoU ≥ 0,5.
- **Précision** : parmi les rectangles proposés, la part qui est une vraie personne (combien de fausses alertes).
- **Rappel** : parmi les vraies personnes, la part trouvée (combien d'oubliés).
- **F1** : la moyenne harmonique des deux, qui punit le déséquilibre.
- **mAP50** : l'aire sous la courbe précision–rappel quand on fait varier le seuil de confiance, à IoU 0,5 ; elle juge
  le modèle sur tous ses seuils, pas sur un seul.
- **mAP50-95** : la même moyenne sur des exigences d'IoU de 0,50 à 0,95 : elle récompense les rectangles bien
  *placés*, pas seulement présents. C'est la métrique standard COCO.
- **IoU moyen des appariés** : la qualité du placement des rectangles trouvés.

**Pourquoi ces choix.** Le comptage reste le juge du produit (Romuald compte des gens, il ne dessine pas de
rectangles). La détection explique *pourquoi* un compte est faux (oubli ou fausse alerte, petite ou grande personne) et
c'est elle qu'un entraînement optimise. Précision/rappel/F1 sont lus au seuil réellement utilisé ; mAP50 et mAP50-95
indépendamment du seuil. Les règles d'appariement suivent COCO, avec deux adaptations : une personne hors zone comptée,
ou au rectangle estimé, ne compte ni pour ni contre ; une détection hors zone n'est pas une fausse alerte.

Les *intervalles de confiance à 95 %* (entre crochets) viennent du rééchantillonnage des images (bootstrap, 1 000
tirages, comme au carnet 02) : la fourchette où la vraie valeur se trouve probablement.""",

"S2_COUNTING": """**Ce que ça a donné (comptage).** Même verdict qu'au carnet 03 : les tuiles sont indispensables (une image
entière rate presque tout), YOLO26s par tuiles 640 ×2 (le service) tient les 5 seuils, YOLO26m fait un peu mieux,
RT-DETR-l est en retrait. YOLO26x, source de la vérité terrain, échoue sur S5 : hors des heures d'exploitation, il voit des personnes
qui n'y sont pas.""",

"S2_DETECTION": """**Ce que ça a donné (détection).** Le classement est le même que pour le comptage : n < s < m. Les
intervalles du F1 ne se chevauchent ni entre n et s ni entre s et m ; ceux du mAP50 séparent n de s, mais se touchent
entre s et m. Le service (YOLO26s) trouve 83 % des
personnes avec 84 % de précision ; ses rectangles trouvés recouvrent la vérité à 0,91 d'IoU en moyenne.

**Attention, biais connu :** YOLO26x a *fabriqué* la plupart des rectangles de la vérité ; son score de détection est
donc gonflé (il se compare à lui-même) et ne sert pas à le choisir. Les autres modèles ne profitent pas de ce biais.""",

"S2_HEIGHT": """**Ce que ça a donné.** Le rappel du service passe d'environ 26 % sous 10 px à 91 % au-dessus de 80 px : les
oubliés sont surtout les **petites silhouettes lointaines** : moins de 40 px, c'est 32 % des personnes mais 58 % des
oubliés. Et le rappel bouge peu entre une IoU exigée de 0,1 et de
0,5 : quand le modèle trouve quelqu'un, il le cadre bien ; il ne le rate pas « de peu ».

**Donc** le levier, c'est de mieux voir les petites personnes (taille et recouvrement des tuiles, puis
entraînement sur nos images) : c'est l'objet du carnet 05.""",

"S2_LINK": """### Test de sensibilité : la vérité complétée

Même calcul, mais en ajoutant les 809 personnes vues à la revue. Si le classement tient, la conclusion ne dépend pas
des oubliés de la vérité terrain.""",

"S2_SENS": """**Ce que ça a donné.** Tous les scores de détection montent (le service : mAP50 0,85 → 0,90), puisque des
« fausses alertes » étaient en fait de vraies personnes ; le classement est inchangé (n < s < m). Un seul seuil de
comptage bascule : YOLO26n dépasse la limite de S2. La conclusion du carnet tient donc avec ou sans ces ajouts.

Enregistrement dans MLflow (un *run* par configuration et par vérité, expérience
`flowview-rectangles`) :""",

"CONCLUSION": """## Ce qu'on retient

- **Rectangles** : 18 181, un par point, retombant exactement sur les comptes par image et par zone ; 140 estimés et
  vérifiés ; exports YOLO et COCO prêts à recevoir d'autres classes.
- **Découverte** : environ 7 % de personnes manquent à la vérité terrain (surtout les foules), à cause d'un filtre de
  la séance B. **Décision à prendre par Romuald** : intégrer ou non les 809 ajouts vus à la revue.
- **Mesure** : la détection confirme le classement du comptage et explique les erreurs : les oubliés sont les petites
  silhouettes. Mieux détecter va avec mieux compter, sans le garantir.
- **Suite (carnet 05)** : Optuna sur les réglages d'usage (seuils, tuiles, recouvrement, NMS, TTA), puis
  *fine-tuning* de YOLO26s sur ces rectangles.""",
}

cells = [
md(TEXT["INTRO"]),
code("""import os, sys, json, warnings
warnings.filterwarnings("ignore", message="IProgress not found")     # its text shows a path of this computer
from pathlib import Path
if Path.cwd().name == "notebooks":
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from flowview import boxes as bx, rect_study as rs

pd.set_option("display.precision", 3)
INK, MUTED, GRID = "#2a2420", "#6b625a", "#e3ded5"
COLOR = {"yolo26n-640": "#b9b1a6", "yolo26n-1280": "#8f877d", "yolo26n-tiles1280": "#8fb3d6",
         "yolo26n-tiles640x2": "#1f4e79", "yolo26s-tiles640x2": "#d08a4f", "yolo26m-tiles640x2": "#8c3f1c",
         "rtdetr-l-tiles640x2": "#4f8a5b", "yolo26x-tiles640x2": "#6d4c8f"}
SHORT = {"yolo26n-640": "n · image 640", "yolo26n-1280": "n · image 1 280", "yolo26n-tiles1280": "n · tuiles 1 280",
         "yolo26n-tiles640x2": "n · tuiles 640 ×2", "yolo26s-tiles640x2": "s · tuiles 640 ×2 (service)",
         "yolo26m-tiles640x2": "m · tuiles 640 ×2", "rtdetr-l-tiles640x2": "RT-DETR-l · tuiles 640 ×2",
         "yolo26x-tiles640x2": "x · tuiles 640 ×2 (source)"}
plt.rcParams.update({"figure.dpi": 110, "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
data = bx.load()
print(len(data["images"]), "images,", sum(len(im["boxes"]) for im in data["images"].values()), "rectangles")"""),

md(TEXT["S1_TITLE"]),
code("""src = pd.DataFrame([{"séance": im["session"], "caméra": f[:3], "origine": it["box_source"], "incertain": it["incertain"]}
                    for f, im in data["images"].items() for it in im["boxes"] if it["label"] == "personne"])
pd.crosstab([src["séance"], src["caméra"]], src["origine"], margins=True, margins_name="total")"""),
md(TEXT["S1_SOURCES"]),
code("""rows, moved = bx.count_check(data)
chk = pd.DataFrame(rows)
print("cases image × zone :", len(chk), "| rectangles ≠ points :", int((chk.points != chk.rectangles).sum()),
      "| total points :", chk.points.sum(), "| total rectangles :", chk.rectangles.sum())
diff = chk[chk.points != chk["rectangles (pieds)"]]
print("si l'on range chaque rectangle par ses propres pieds :", len(diff), "cases changent,",
      int((diff["rectangles (pieds)"] - diff.points).abs().sum()), "personnes déplacées")
pd.DataFrame(moved).groupby(["zone point", "zone rectangle", "origine"]).size().rename("rectangles").reset_index()"""),
md(TEXT["S1_COUNTS"]),
code("""review = json.loads(bx.REVIEW.read_text(encoding="utf-8"))
pd.DataFrame([{"cas": k, **v} for k, v in review["summary"].items()]).set_index("cas")"""),
md(TEXT["S1_REVIEW"]),
code("""h = pd.Series([it["box"][3] - it["box"][1] for im in data["images"].values() for it in im["boxes"]
               if it["label"] == "personne"])
fig, ax = plt.subplots(figsize=(7, 2.8))
ax.hist(np.log10(h.clip(lower=2)), bins=50, color="#1f4e79")
ax.set_xticks(np.log10([5, 10, 20, 40, 80, 160])); ax.set_xticklabels([5, 10, 20, 40, 80, 160])
ax.set_xlabel("hauteur du rectangle (px, échelle log)"); ax.set_ylabel("personnes")
ax.set_title("Une personne sur trois fait moins de 40 px de haut")
plt.show()
h.describe(percentiles=[.1, .25, .5, .75, .9]).to_frame("hauteur (px)").T"""),
md(TEXT["S1_SAMPLE"]),

md(TEXT["S2_TITLE"]),
code("""s = rs.setup()
res = {n: rs.evaluate(s, n) for n in rs.NAMES if n in s["dets"]}
tab = rs.table(res)
print(len(s["test"]), "images dans la moitié test, dont", len(s["day_test"]), "de jour (détection)")"""),
code("""def ci_txt(v, lo, hi, pct):
    f = (lambda x: f"{100 * x:.1f} %") if pct else (lambda x: f"{x:.2f}")
    return f"{f(v)} [{f(lo)} ; {f(hi)}]"

LIMIT = {"S1": "≤ 20 %", "S2": "≤ 1,5", "S3": "±10 %", "S4": "≤ 25 %", "S5": "≤ 0,5"}
pd.DataFrame({SHORT[n]: {f"{k} ({LIMIT[k]})": ci_txt(tab.loc[n, k], *tab.loc[n, f"{k} IC"], k in ("S1", "S3", "S4"))
                         for k in LIMIT} | {"seuils tenus": f"{tab.loc[n, 'seuils tenus']} / 5",
                                            "tenus, IC compris": f"{tab.loc[n, 'tenus, IC compris']} / 5"}
              for n in res}).T"""),
md(TEXT["S2_COUNTING"]),
code("""det = pd.DataFrame({SHORT[n]: {"précision": tab.loc[n, "précision"], "rappel": tab.loc[n, "rappel"],
                               "F1": ci_txt(tab.loc[n, "F1"], *tab.loc[n, "F1 IC"], False),
                               "IoU moyen (appariés)": tab.loc[n, "IoU moyen"],
                               "mAP50": ci_txt(tab.loc[n, "mAP50"], *tab.loc[n, "mAP50 IC"], False),
                               "mAP50-95": tab.loc[n, "mAP50-95"]} for n in res}).T
det"""),
md(TEXT["S2_DETECTION"]),
code("""fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
for n in res:
    bh = pd.DataFrame(res[n]["det"]["par hauteur"])
    axes[0].plot(bh["hauteur"], bh["rappel"], marker="o", color=COLOR[n], label=SHORT[n])
    ri = res[n]["det"]["rappel par IoU"]
    axes[1].plot(list(ri), list(ri.values()), marker="o", color=COLOR[n])
axes[0].set_title("Rappel selon la hauteur de la personne"); axes[0].set_ylabel("rappel")
axes[1].set_title("Rappel selon l'exigence d'IoU"); axes[1].set_xlabel("seuil d'IoU pour être « trouvé »")
plt.tight_layout()
fig.legend(*axes[0].get_legend_handles_labels(), fontsize=8, ncol=4, loc="upper center", bbox_to_anchor=(.5, 0))
plt.show()
pd.DataFrame({SHORT[n]: {r["hauteur"]: r["rappel"] for r in res[n]["det"]["par hauteur"]} for n in res}).T"""),
md(TEXT["S2_HEIGHT"]),
code("""fig, ax = plt.subplots(figsize=(6.5, 4))
for n in res:
    if n in ("yolo26n-640", "yolo26n-1280"):
        continue
    ax.scatter(tab.loc[n, "mAP50-95"], tab.loc[n, "S1"], s=60, color=COLOR[n])
    ax.annotate(SHORT[n], (tab.loc[n, "mAP50-95"], tab.loc[n, "S1"]), xytext=(5, 4), textcoords="offset points", fontsize=8)
ax.set_xlabel("mAP50-95 (détection)"); ax.set_ylabel("S1, erreur relative médiane (comptage)")
ax.set_title("Mieux détecter aide à compter, sans le garantir")
plt.show()"""),
md(TEXT["S2_LINK"]),
code("""sa = rs.augmented(s)
resa = {n: rs.evaluate(sa, n) for n in rs.NAMES if n in sa["dets"]}
taba = rs.table(resa)
print(len(sa["additions"]), "personnes ajoutées")
pd.DataFrame({SHORT[n]: {"seuils tenus (officielle)": tab.loc[n, "seuils tenus"], "seuils tenus (complétée)": taba.loc[n, "seuils tenus"],
                         "S2 (complétée)": taba.loc[n, "S2"], "mAP50 (officielle)": tab.loc[n, "mAP50"],
                         "mAP50 (complétée)": taba.loc[n, "mAP50"], "mAP50-95 (complétée)": taba.loc[n, "mAP50-95"]}
              for n in res}).T"""),
md(TEXT["S2_SENS"]),
code("""import mlflow
mlflow.set_tracking_uri("sqlite:///mlflow.db")
exp = mlflow.set_experiment(rs.EXPERIMENT)
logged = lambda: mlflow.search_runs([exp.experiment_id], "tags.notebook = '04'")
if logged().empty:                        # never twice for the same results
    rs.log_runs(res, step="2", tags={"notebook": "04", "vérité": "officielle"})
    rs.log_runs(resa, step="2", tags={"notebook": "04", "vérité": "complétée par la revue (sensibilité)"})
print(f"{len(logged())} runs dans l'expérience MLflow « {rs.EXPERIMENT} » (mlflow ui --backend-store-uri sqlite:///mlflow.db)")"""),
md(TEXT["CONCLUSION"]),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, "notebooks/04_rectangles_et_metriques.ipynb")
print("written")
