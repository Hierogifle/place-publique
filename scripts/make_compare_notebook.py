"""Write notebooks/03_comparaison_modeles.ipynb (step 1.10). Re-run: python scripts/make_compare_notebook.py, then
execute it. The detections must be cached first (python -m flowview.evaluate detect <config>), and the cost measured
(python -m flowview.compare timing gpu, then cpu)."""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# 03 · Comparaison des modèles (étape 1.10)

Le notebook 01 a choisi une configuration, le notebook 02 l'a examinée de près. Celui-ci **compare toutes les configurations de la même façon**, pour savoir si un autre modèle ferait mieux, et à quel prix.

- **Configurations :**
  - les quatre du notebook 01 (YOLO26n sur l'image entière en 640 et 1 280 px, en tuiles de 1 280 px, et en tuiles de 640 px agrandies, celle du service) ;
  - deux YOLO26 plus gros, **s** et **m**, avec les tuiles du service ;
  - **RT-DETR-l**, une autre famille : un détecteur à transformer, entraîné lui aussi sur COCO.
- **Même protocole pour tous :** les seuils sont réglés caméra par caméra sur la moitié de réglage, avec la règle de la fiche 0041, puis jugés sur la **moitié test**. Aucune configuration n'est avantagée par un réglage fait à la main.
- **Trois familles de mesures :**
  - **le comptage**, ce que le client achète : S1 à S5 de `docs/evaluation.md`, avec leur intervalle de confiance à 95 % (bootstrap, 2 000 tirages) ;
  - **la détection**, ce que mesurent les articles : précision, rappel, F1, **AP50** et **AP50-95** (l'AP moyen sur les seuils d'IoU de 0,5 à 0,95, comme COCO) ;
  - **le coût :** secondes par image sur la carte graphique et sur le processeur (le conteneur Docker du service tourne sur processeur), nombre de paramètres.
- **« Le service »** désigne ici YOLO26n en tuiles de 640 px agrandies, le service au moment de la comparaison. **Depuis la fiche 0045, le service compte avec YOLO26s.**
- **Suivi :** chaque configuration est enregistrée comme un run MLflow (§ 8).
- **Vie privée :** aucune image de webcam dans ce notebook ni dans MLflow, seulement des chiffres."""),
code("""import os, sys, json
from pathlib import Path
if Path.cwd().name == "notebooks":
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from flowview import evaluate as ev, stats, study, compare

pd.set_option("display.precision", 3)
INK, MUTED, GRID = "#2a2420", "#6b625a", "#e3ded5"
# hue = family and size: greys are out of the race, blues are YOLO26n, oranges bigger YOLO26, green another family
COLOR = {"yolo26n-640": "#b9b1a6", "yolo26n-1280": "#8f877d", "yolo26n-tiles1280": "#8fb3d6",
         "yolo26n-tiles640x2": "#1f4e79", "yolo26s-tiles640x2": "#d08a4f", "yolo26m-tiles640x2": "#8c3f1c",
         "rtdetr-l-tiles640x2": "#4f8a5b"}
SHORT = {"yolo26n-640": "n · image 640", "yolo26n-1280": "n · image 1 280", "yolo26n-tiles1280": "n · tuiles 1 280",
         "yolo26n-tiles640x2": "n · tuiles 640 ×2 (service)", "yolo26s-tiles640x2": "s · tuiles 640 ×2",
         "yolo26m-tiles640x2": "m · tuiles 640 ×2", "rtdetr-l-tiles640x2": "RT-DETR-l · tuiles 640 ×2"}
plt.rcParams.update({"figure.dpi": 110, "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})

s = study.setup()
NAMES = [n for n in compare.INFO if n in s["dets"]]
res = {n: compare.evaluate(s, n) for n in NAMES}
timing = json.loads(compare.TIMING.read_text(encoding="utf-8")) if compare.TIMING.exists() else {}
tab = compare.table(res, timing)
SERVICE = study.STUDIED
day_test = [f for f in s["test"] if s["gt"][f]["moment"] in ev.OPERATING]
files_b = [f for f in day_test if f in s["truth"]]           # same order as study.ap_inputs
print(f"{len(NAMES)} configurations ; moitié test : {len(s['test'])} images, dont {len(day_test)} de jour "
      f"et {len(files_b)} de jour annotées personne par personne (séance B)")"""),

md("## 1. Les configurations et leurs seuils"),
code("""cfg = pd.DataFrame({n: {"modèle": compare.INFO[n][0], "entrée": compare.INFO[n][1],
                        "M paramètres": tab.loc[n, "M paramètres"],
                        "seuils de jour (ARC / GRZ / MTB)": " / ".join(f"{res[n]['conf'][c]:.2f}" for c in ev.CAMERA),
                        "seuil hors exploitation": res[n]["conf_off"]} for n in NAMES}).T
cfg"""),
md("""**Lecture.** Les seuils sortent de la même règle pour toutes les configurations : sur la moitié de réglage, caméra par caméra, le plus grand nombre de seuils S1 à S4 tenus, puis le biais le plus faible. La grille va de 0,15 à 0,70. Quand une configuration prend 0,15 partout, elle aurait peut-être voulu descendre plus bas : c'est le cas des modèles sur l'image entière, qui voient trop peu de monde."""),

md("## 2. Le comptage : S1 à S5, avec leur incertitude"),
code("""def ci_txt(v, lo, hi, pct):
    f = (lambda x: f"{100 * x:.1f} %") if pct else (lambda x: f"{x:.2f}")
    return f"{f(v)} [{f(lo)} ; {f(hi)}]"

LIMIT = {"S1": "≤ 20 %", "S2": "≤ 1,5", "S3": "±10 %", "S4": "≤ 25 %", "S5": "≤ 0,5"}
show = pd.DataFrame({SHORT[n]: {f"{k} ({LIMIT[k]})": ci_txt(tab.loc[n, k], *tab.loc[n, f"{k} IC"], k in ("S1", "S3", "S4"))
                                for k in LIMIT} | {"seuils tenus": f"{tab.loc[n, 'seuils tenus']} / 5",
                                                   "tenus, IC compris": f"{tab.loc[n, 'tenus, IC compris']} / 5"}
                     for n in NAMES}).T
show"""),
code("""# S1 per camera: where each configuration gains or loses
per_cam = pd.DataFrame({SHORT[n]: res[n]["images"].query("jour and vrai >= 5").groupby("camera")["erreur rel."].median()
                        for n in NAMES}).T.rename(columns=lambda c: f"S1 {c}")
per_cam.style.format("{:.1%}").background_gradient(cmap="Oranges", vmin=0, vmax=0.3)"""),

md("## 3. Chaque configuration contre le service, image par image"),
code("""pv = compare.paired_vs(res)
pv.index = [SHORT[n] for n in pv.index]
pv.style.format({"écart médian d'erreur": "{:+.1%}", "IC bas": "{:+.1%}", "IC haut": "{:+.1%}",
                 "p": "{:.2g}", "p corrigé (Holm)": "{:.2g}"})"""),
md("""**Lecture.** Pour chaque image de jour à au moins 5 personnes, on compare l'erreur relative de la configuration à celle du service, sur la même image.
- **Écart médian :** négatif, la configuration se trompe moins que le service ; positif, plus. Son intervalle vient du bootstrap.
- **Test :** Wilcoxon apparié, puis correction de Holm parce qu'on fait plusieurs comparaisons à la fois. Un p corrigé au-dessus de 0,05 veut dire que la différence n'est pas démontrée sur cette moitié test, pas qu'elle est nulle."""),

md("## 4. La détection : précision, rappel et AP"),
code("""det = tab[["précision", "rappel", "F1", "AP50", "AP50 IC", "AP50-95"]].copy()
det["AP50 IC"] = det["AP50 IC"].map(lambda t: f"[{t[0]:.3f} ; {t[1]:.3f}]")
det.index = [SHORT[n] for n in det.index]
det"""),
md("""**Deux façons d'apparier, deux usages.**
- **Précision, rappel et F1** reprennent l'appariement du notebook 02 : une personne est retrouvée si une détection a les pieds près des siens (rayon de 0,7 fois sa hauteur). C'est ce qui compte pour le comptage par zone. Ils sont pris **aux seuils de la configuration**.
- **L'AP** suit la règle de COCO : une détection est juste si sa boîte recouvre assez celle de la personne (IoU ≥ 0,5 pour AP50, de 0,5 à 0,95 pour AP50-95). Il est calculé **sur tous les seuils à la fois**, de 0,05 à 1.
- **Images :** les 75 images de jour de la moitié test annotées personne par personne (séance B), dans les zones comptées."""),
code("""def pr_curve(ap_in, thr=0.5):
    fl = [stats.ap_flags(t, d, sc, thr) for t, d, sc in ap_in]
    n = sum(len(t) for t, _, _ in ap_in)
    sc = np.concatenate([f[0] for f in fl]); tp = np.concatenate([f[1] for f in fl])
    o = np.argsort(-sc, kind="stable")
    ctp = np.cumsum(tp[o])
    return ctp / n, ctp / np.arange(1, len(o) + 1), fl, n

def operating(fl, n, n_name):
    rule = ev.conf_rule(res[n_name]["conf"], res[n_name]["conf_off"], s["gt"])
    keep = [f[0] >= rule(fn) for f, fn in zip(fl, files_b)]
    tp = sum(f[1][k].sum() for f, k in zip(fl, keep)); nd = sum(k.sum() for k in keep)
    return tp / n, tp / nd if nd else np.nan

fig, ax = plt.subplots(figsize=(7.6, 6.6))
for n in NAMES:
    rec, pre, fl, nt = pr_curve(res[n]["ap_inputs"])
    lw = 2.6 if n == SERVICE else 1.6
    ax.plot(rec, pre, color=COLOR[n], lw=lw, label=f"{SHORT[n]} (AP50 {tab.loc[n, 'AP50']:.2f})", zorder=3 if n == SERVICE else 2)
    r0, p0 = operating(fl, nt, n)
    ax.scatter([r0], [p0], s=46, color=COLOR[n], edgecolor=INK, lw=0.8, zorder=4)
ax.set(xlim=(0, 1), ylim=(0.3, 1.0), xlabel="rappel (personnes retrouvées)", ylabel="précision (détections justes)",
       title="Précision et rappel à IoU 0,5, tous seuils confondus")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=8.5)
ax.text(0.99, 0.985, "● seuils retenus pour chaque configuration", transform=ax.transAxes, ha="right", va="top",
        fontsize=8.5, color=MUTED)
plt.tight_layout(); plt.show()"""),

md("## 5. Le coût"),
code("""BUDGET = 300 / 3          # 3 cameras every 5 minutes on one processor
cost = tab[["M paramètres", "s/image GPU", "s/image CPU"]].copy()
cost["images par 5 min (CPU)"] = 300 / cost["s/image CPU"]
cost.index = [SHORT[n] for n in cost.index]
print("Chronométrage :", {k: timing[SERVICE].get(f"images chronométrées {k}") for k in ("gpu", "cpu")} if SERVICE in timing else "absent",
      "images de jour de la moitié test (par caméra, la plus chargée et une médiane), modèle chargé et chauffé")
cost"""),
code("""# label offsets (points) chosen so that no two labels overlap and none leaves the axes
LABEL = {"S1": {"yolo26n-tiles1280": (-9, 3, "right"), "rtdetr-l-tiles640x2": (-11, 3, "right")},
         "AP50-95": {"yolo26n-tiles1280": (-9, -6, "right"), "yolo26n-tiles640x2": (-8, 5, "right"),
                     "yolo26s-tiles640x2": (-10, 2, "right"),
                     "yolo26m-tiles640x2": (-12, 2, "right"), "rtdetr-l-tiles640x2": (-13, -12, "right")}}
fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), sharex=True)
for ax, key, label, log in ((axes[0], "S1", "S1 : erreur relative médiane (échelle log)", True),
                            (axes[1], "AP50-95", "AP50-95", False)):
    for n in NAMES:
        x = tab.loc[n, "s/image CPU"]
        if not np.isfinite(x):
            continue
        y = tab.loc[n, key]
        size = 30 + 9 * tab.loc[n, "M paramètres"]
        if key == "S1":
            lo, hi = tab.loc[n, "S1 IC"]
            ax.errorbar([x], [y], yerr=[[y - lo], [hi - y]], color=COLOR[n], lw=1.2, capsize=3, zorder=2)
        ax.scatter([x], [y], s=size, color=COLOR[n], edgecolor=INK, lw=0.8, zorder=3)
        dx, dy, ha = LABEL[key].get(n, (8, 3, "left"))
        ax.annotate(SHORT[n], (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=8, color=INK, ha=ha)
    ax.axvspan(BUDGET, 1e4, color="#f3e3d3", zorder=0)
    ax.set(xscale="log", xlabel="secondes par image sur processeur (échelle log)", ylabel=label)
    if log:
        ax.set_yscale("log"); ax.axhline(0.20, color=MUTED, ls="--", lw=1)
        ax.text(0.02, 0.20, " seuil S1 : 20 %", transform=ax.get_yaxis_transform(), va="bottom", fontsize=8, color=MUTED)
axes[0].set_xlim(right=max(BUDGET * 2.2, np.nanmax(tab["s/image CPU"]) * 2))
axes[0].text(BUDGET * 1.06, 0.97, "hors budget :\\n3 caméras / 5 min", transform=axes[0].get_xaxis_transform(),
             va="top", fontsize=8, color="#8c3f1c")
axes[0].set_title("Justesse du comptage selon le coût"); axes[1].set_title("Qualité des boîtes selon le coût")
fig.text(0.01, -0.02, "Taille du point : nombre de paramètres. Barres : intervalle de confiance à 95 % de S1.",
         fontsize=8.5, color=MUTED)
plt.tight_layout(); plt.show()"""),

md("""**Le chemin réel du service.** Les temps ci-dessus viennent de l'évaluation, qui passe les tuiles par paquets de 16 à 2. Le service, lui, les passe une par une et garde aussi la marge d'une personne autour des zones. `scripts/cpu_benchmark.py` chronomètre ce chemin-là (`app.inference`), sur les mêmes 6 images, processeur seul, avec un nombre de threads imposé. Un cycle, c'est une image par caméra : il doit tenir en 5 minutes."""),
code("""svc_path = Path("data/reference/baseline/cpu_service.json")
if svc_path.exists():
    svc = json.loads(svc_path.read_text(encoding="utf-8"))
    rows = []
    for v in svc.values():
        im = pd.DataFrame(v["images"])
        per_cam = im.groupby("camera")["seconds"].mean()
        rows.append({"modèle": Path(v["weights"]).stem, "threads": v["threads"], "s / image (moyenne)": im["seconds"].mean(),
                     "ARC": per_cam["ARC"], "GRZ": per_cam["GRZ"], "MTB": per_cam["MTB"],
                     "cycle des 3 caméras (s)": per_cam.sum(), "part des 5 min": per_cam.sum() / 300})
    cyc = pd.DataFrame(rows).sort_values(["modèle", "threads"], ascending=[True, False]).set_index(["modèle", "threads"])
    display(cyc.style.format({"part des 5 min": "{:.0%}"}, precision=1))
else:
    print("Pas encore mesuré : python scripts/cpu_benchmark.py 8 4 2 1")"""),

md("""## 6. Pourquoi un bon AP ne garantit pas un bon comptage

C'est la question Q2 de la veille. Le comptage ne voit que le **solde** : détections en trop moins personnes oubliées. L'AP, lui, pénalise chaque oubli et chaque fausse détection, même quand ils se compensent. Il juge aussi la forme de la boîte (IoU), qui ne change pas le compte."""),
code("""pts = res[SERVICE]["points"]
rows = []
for r in pts.values():
    tp = len(r["pairs"]); n_p, n_d = len(r["people"]), len(r["dets"])
    if n_p >= 5:
        rows.append({"oubliées": n_p - tp, "en trop": n_d - tp, "vrai": n_p,
                     "F1": 2 * tp / (n_p + n_d), "erreur de compte": abs(n_d - n_p) / n_p})
pp = pd.DataFrame(rows)
fig, axes = plt.subplots(1, 2, figsize=(12, 4.9))
ax = axes[0]
m = max(pp["oubliées"].max(), pp["en trop"].max()) * 1.08
ax.plot([1, m], [1, m], color=MUTED, lw=1, ls="--")
sc = ax.scatter(pp["oubliées"].clip(lower=1), pp["en trop"].clip(lower=1), c=pp["erreur de compte"], cmap="Oranges",
                vmin=0, vmax=0.4, s=34, edgecolor=INK, lw=0.5)
ax.set(xscale="log", yscale="log", xlabel="personnes oubliées (log)", ylabel="détections en trop (log)",
       title="Les erreurs se compensent dans le compte")
ax.text(0.04, 0.96, "sur la diagonale, le compte est juste\\nalors que la détection se trompe", transform=ax.transAxes,
        va="top", fontsize=8.5, color=MUTED)
fig.colorbar(sc, ax=ax, label="erreur relative du compte", format=lambda v, _: f"{100 * v:.0f} %")
ax = axes[1]
ax.scatter(pp["F1"], pp["erreur de compte"], s=34, color=COLOR[SERVICE], edgecolor=INK, lw=0.5)
rho = stats.spearman(pp["F1"].to_numpy(), pp["erreur de compte"].to_numpy())
ax.set(xlabel="F1 de l'image (qualité de détection)", ylabel="erreur relative du compte",
       title=f"Le F1 d'une image prédit mal son erreur de compte (Spearman {rho:.2f})")
ax.yaxis.set_major_formatter(lambda v, _: f"{100 * v:.0f} %")
fig.text(0.01, -0.02, f"Service, {len(pp)} images de jour de la moitié test (séance B) à au moins 5 personnes, aux seuils du service. "
         "Une image sans oubli ou sans détection en trop est placée à 1.", fontsize=8.5, color=MUTED)
plt.tight_layout(); plt.show()
print(f"Images dont le compte est à moins de 5 % du vrai : {(pp['erreur de compte'] < .05).mean():.0%} ; "
      f"parmi elles, F1 médian {pp.loc[pp['erreur de compte'] < .05, 'F1'].median():.2f}")"""),

md("## 7. Les petites personnes : un plus gros modèle aide-t-il ?"),
code("""order = [study.height_bin((lo + hi) / 2 if hi < 10_000 else lo + 1) for lo, hi in study.HEIGHT_BINS]
fig, ax = plt.subplots(figsize=(8.4, 4.8))
for n in NAMES:
    if "tiles" not in n:
        continue
    r = study.prf_by(res[n]["points"], lambda f, x: study.height_bin(x["h"]))["rappel"].reindex(order)
    ax.plot(range(len(order)), r.to_numpy(), marker="o", color=COLOR[n], lw=2.6 if n == SERVICE else 1.6, label=SHORT[n])
ax.set_xticks(range(len(order)), [o.replace("px", "px de haut") if i == 0 else o for i, o in enumerate(order)])
ax.set(ylim=(0, 1), ylabel="rappel", xlabel="hauteur de la personne dans l'image",
       title="Personnes retrouvées selon leur taille, aux seuils de chaque configuration")
ax.legend(loc="lower right", fontsize=8.5)
plt.tight_layout(); plt.show()
n_people = pd.Series([study.height_bin(p["h"]) for r in res[SERVICE]["points"].values() for p in r["people"]]).value_counts().reindex(order)
print("Personnes par tranche :", n_people.to_dict())"""),

md("""## 8. Le suivi dans MLflow

Chaque configuration devient un run de l'expérience `flowview-comparaison`, avec :
- **ses paramètres :** poids, taille d'entrée, tuiles, seuils retenus ;
- **ses mesures :** S1 à S5 et leurs intervalles, précision, rappel, F1, AP50 et son intervalle, AP50-95, temps par image, paramètres ;
- **un fichier :** les chiffres image par image de la moitié test (vrai, compté, écart), sans aucune image.

La base `mlflow.db` reste en local, hors de Git. Pour l'ouvrir : `mlflow ui --backend-store-uri sqlite:///mlflow.db`, puis http://127.0.0.1:5000."""),
code("""ids = compare.log_mlflow(res, timing)
print(len(ids), "runs enregistrés dans", compare.MLFLOW_URI)"""),

md("""## 9. Conclusions

1. **Découper l'image reste indispensable.** Sur l'image entière, YOLO26n ne retrouve que 2 à 5 % des personnes, quelle que soit la taille d'entrée.
2. **À même modèle (YOLO26n), les deux découpages comptent aussi bien.** À seuils réglés par caméra, les tuiles de 1 280 px et celles du service ont la même erreur image par image (p = 0,70). Le service garde l'avantage :
   - **S5 :** 0,22 contre 0,91 détection en trop la nuit ;
   - **personnes de moins de 10 px :** rappel de 0,43 contre 0,20 ;
   - **AP50-95 :** 0,58 contre 0,55.
3. **Un YOLO26 plus gros compte mieux, sur tous les seuils :**

   | | S1 | S2 | S4 | AP50-95 | rappel |
   |---|---|---|---|---|---|
   | YOLO26n (service) | 8,1 % | 1,13 | 9,4 % | 0,58 | 0,83 |
   | YOLO26s | 6,2 % | 0,67 | 5,2 % | 0,70 | 0,85 |
   | YOLO26m | 5,2 % | 0,40 | 3,1 % | 0,73 | 0,87 |

   - **S2, le point faible du service** (intervalle jusqu'à 1,87 pour une limite de 1,5), tient sur tout son intervalle avec s (jusqu'à 1,20) et m (jusqu'à 0,73).
   - **Image par image**, s et m se trompent moins que le service sur 40 images, plus sur 24 et 21. L'écart médian est d'environ 1 point (p = 0,02), mais il **n'est plus démontré après la correction de Holm** (p = 0,053). Le gain se lit surtout sur les petites scènes (S2) et les foules (S4), pas sur l'image médiane.
4. **RT-DETR-l, l'autre famille, compte moins bien** que le service : S1 de 15,6 %, S2 de 1,8 (raté), sous-comptage de 7,9 %, moins bon image par image (p corrigé 0,002). Son rappel plafonne à 0,78, même sur les grandes personnes. Il est aussi le plus lent.
5. **Le coût sur processeur départage s et m.** Sur ce portable (i7-13620H, 8 threads utilisés), un cycle des trois caméras prend 54 s avec n et 142 s avec s, contre 300 s disponibles. Avec 4 threads, s prend encore 173 s. YOLO26m prend 377 s par cycle avec 8 threads : **il ne tient pas dans le budget sur processeur**.
6. **Un bon AP ne garantit pas un bon comptage.** Les tuiles de 1 280 px et RT-DETR ont le même AP50 (0,79), mais l'erreur de compte de RT-DETR est 1,7 fois plus grande. Sur une image, le F1 prédit mal l'erreur de compte (Spearman −0,29) : 40 % des images ont un compte à moins de 5 % du vrai, avec un F1 médian de 0,84, parce que les oublis et les détections en trop se compensent.

**Limites.**
- **Vérité terrain :** elle part des candidats de YOLO26x, revus un par un (fiche 0036). Une personne que x n'a jamais proposée en est absente, et un modèle qui la trouve est compté en erreur. Ce biais favorise les modèles proches de x, donc les YOLO26 plus gros, **surtout sur la précision**. Le rappel y est moins sensible, car chaque personne de la vérité a été vérifiée : or s et m retrouvent aussi plus de personnes réelles (0,85 et 0,87 contre 0,83).
- **Petites personnes :** sous 10 px de haut, s et m en retrouvent moins que n (0,29 et 0,25 contre 0,43). Le gain vient des personnes de plus de 20 px.
- **Chronométrage :** 6 images, une seule machine. Un serveur plus lent, ou un conteneur limité à moins de cœurs, change la marge (voir `notes_cpu.md`).

**Décision de Romuald (fiche 0045) :** le service passe à **YOLO26s**, avec ses seuils réglés ici (Arcabulle 0,20, Grizzly 0,15, Mont-Blanc 0,15, hors exploitation 0,25). Il améliore S2 et S4 et tient le budget sur processeur. Le statut des zones a été remesuré avec la règle de la fiche 0042 : **A3 « Pistes proches » passe de comptée à tendance** (biais −18 %), les autres zones gardent leur statut."""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, "notebooks/03_comparaison_modeles.ipynb")
print("written")
