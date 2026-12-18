"""Write notebooks/02_statistiques.ipynb (step 1.9). Re-run: python scripts/make_stats_notebook.py, then execute it."""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# 02 · Statistiques : le comptage tient-il, où, et pourquoi ? (étape 1.9)

Le notebook 01 dit si le modèle passe les seuils. Celui-ci dit **avec quelle certitude**, **où** il se trompe et **pourquoi**.

- **Réglages :** ceux du service des étapes 1.8 à 1.10, avec **YOLO26n**. Tuiles de 640 px agrandies deux fois, un seuil par caméra (fixés dans `flowview/study.py`), zones v3.1 sans G3 (fiches 0041 et 0042). Depuis la fiche 0045, le service compte avec YOLO26s : le notebook 03 compare les deux modèles.
- **Images :** la **moitié test** de la fiche 0041, jamais vue par le réglage. Elle compte 109 images : 86 de jour (71 à au moins 5 personnes, 15 en dessous) et 23 hors des heures d'exploitation. Les comparaisons point par point portent sur la séance B, la seule annotée personne par personne.
- **Incertitude :** chaque chiffre a son intervalle de confiance à 95 %, calculé par bootstrap sur 2 000 tirages d'images, avec une graine fixe. C'est la règle de `docs/evaluation.md`.
- **Tests :** rangs (Wilcoxon, Kruskal-Wallis), p-valeurs par permutation ou par approximation normale, correction de Holm quand on teste plusieurs choses à la fois. Tout est codé dans `flowview/stats.py`, sans scipy, et testé dans `tests/test_stats.py`.
- **Vie privée :** le dépôt est public, donc **aucune image de webcam** dans ce notebook. Les figures ne montrent que des chiffres et le contour des zones."""),
code("""import os, sys
from pathlib import Path
if Path.cwd().name == "notebooks":
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from flowview import evaluate as ev, quality, stats, study
from PIL import Image, ImageDraw, ImageFilter

pd.set_option("display.precision", 3)
INK, MUTED, GRID = "#2a2420", "#6b625a", "#e3ded5"
CAM = {"ARC": ("Arcabulle", "#3b6ea5"), "GRZ": ("Grizzly", "#c0703c"), "MTB": ("Mont-Blanc", "#4f8a5b")}
plt.rcParams.update({"figure.dpi": 110, "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
pct = lambda v: f"{100 * v:+.1f} %" if v < 0 or v > 0 else "0 %"

s = study.setup()
test = s["test"]
img = study.images(s, test)
day = img[img.jour]
big, small, high = day[day.vrai >= 5], day[day.vrai < 5], day[(day.vrai >= 5) & (day.affluence == "haute")]
night = img[~img.jour]
print(f"Moitié test : {len(img)} images, {len(day)} de jour ({len(big)} à ≥ 5 personnes, {len(small)} en dessous, "
      f"{len(high)} en forte affluence), {len(night)} hors exploitation")
print("Seuils de YOLO26n :", s["conf"], "hors exploitation :", s["conf_off"])"""),

md("## 1. Les cinq seuils, avec leur incertitude"),
code("""rows = [
    ("S1 erreur relative médiane (≥ 5)", big["erreur rel."], np.median, "≤ 20 %", lambda v: v <= .20),
    ("S2 MAE (< 5)", small["écart"].abs(), np.mean, "≤ 1,5", lambda v: v <= 1.5),
    ("S3 biais relatif moyen (≥ 5)", big["biais rel."], np.mean, "−10 % à +10 %", lambda v: -.10 <= v <= .10),
    ("S4 erreur relative médiane, haute", high["erreur rel."], np.median, "≤ 25 %", lambda v: v <= .25),
    ("S5 détections en trop par image, hors exploitation", (night["compté"] - night["vrai"]).clip(lower=0), np.mean,
     "≤ 0,5", lambda v: v <= .5)]
t = []
for name, values, stat, limit, ok in rows:
    v, lo, hi = stats.bootstrap_ci(values.to_numpy(), stat)
    t.append({"mesure": name, "images": len(values), "valeur": v, "IC 95 % bas": lo, "IC 95 % haut": hi, "seuil": limit,
              "tenu": "✅" if ok(v) else "❌", "tenu sur tout l'intervalle": "✅" if ok(lo) and ok(hi) else "⚠️"})
ci = pd.DataFrame(t).set_index("mesure")
ci"""),
md("""**Lecture.** La colonne « tenu sur tout l'intervalle » est plus exigeante que le seuil. Elle demande que la borne la moins favorable de l'intervalle passe encore. Quand elle affiche ⚠️, le seuil est tenu sur la valeur mesurée, mais la moitié test est trop petite pour l'affirmer avec 95 % de certitude."""),

md("## 2. Compté contre vrai, image par image"),
code("""fig, ax = plt.subplots(figsize=(6.4, 6))
lim = max(day.vrai.max(), day["compté"].max()) * 1.15
xs = np.geomspace(1, lim, 50)
ax.fill_between(xs, xs * .8, xs * 1.2, color=GRID, alpha=.7, lw=0, label="± 20 %")
ax.plot([0.8, lim], [0.8, lim], color=INK, lw=1, label="compté = vrai")
for c, (name, col) in CAM.items():
    d = day[day.camera == c]
    ax.scatter(d.vrai + 1, d["compté"] + 1, s=26, color=col, alpha=.85, edgecolor="white", lw=.5, label=name)
ax.set(xscale="log", yscale="log", xlim=(0.8, lim), ylim=(0.8, lim), aspect="equal",
       xlabel="personnes vraies + 1 (échelle log)", ylabel="personnes comptées + 1 (échelle log)",
       title=f"Le compte suit le vrai sur trois ordres de grandeur ({len(day)} images de jour)")
ax.legend(loc="upper left")
plt.show()"""),
code("""def agreement(d):
    r = {"images": len(d), "Pearson r": stats.pearson(d.vrai, d["compté"]), "Spearman ρ": stats.spearman(d.vrai, d["compté"]),
         "R² sur y = x": stats.r2_identity(d.vrai, d["compté"])}
    pairs = d[["vrai", "compté"]].to_numpy()
    for k, f in (("Spearman ρ", lambda a: stats.spearman(a[:, 0], a[:, 1])), ("R² sur y = x", lambda a: stats.r2_identity(a[:, 0], a[:, 1]))):
        _, lo, hi = stats.bootstrap_ci(pairs, f)
        r[k + " IC 95 %"] = f"[{lo:.3f} ; {hi:.3f}]"
    return r
pd.DataFrame({CAM[c][0]: agreement(day[day.camera == c]) for c in CAM} | {"Ensemble": agreement(day)}).T"""),
md("""**Lecture.** Le **R² sur y = x** mesure la part de la variance des comptes vrais que le compte explique **tel qu'il sort du service**, sans droite ajustée. Une droite ajustée cacherait un biais systématique : un compteur qui donnerait toujours la moitié du vrai aurait r = 1, mais un mauvais R² sur y = x. Spearman ne regarde que l'ordre des images : il dit si le compte classe bien les moments calmes et chargés."""),

md("## 3. Bland-Altman : l'accord, et ses limites à 95 %"),
code("""ba = stats.bland_altman(big.vrai, big["compté"])
cams = big.camera.to_numpy()
fig, ax = plt.subplots(figsize=(8, 4.6))
for c, (name, col) in CAM.items():
    k = cams[(big.vrai + big["compté"]).to_numpy() > 0] == c
    ax.scatter(ba["mean"][k], ba["diff"][k] * 100, s=26, color=col, alpha=.85, edgecolor="white", lw=.5, label=name)
for y, txt, ls in ((ba["bias"], "biais", "-"), (ba["low"], "limite basse", "--"), (ba["high"], "limite haute", "--")):
    ax.axhline(y * 100, color=INK, lw=1, ls=ls)
    ax.annotate(f"{txt} {y * 100:+.1f} %", (1, y * 100), xycoords=("axes fraction", "data"), xytext=(-4, 4),
                textcoords="offset points", ha="right", color=INK, fontsize=9)
ax.axhline(0, color=MUTED, lw=.6)
ax.set(xscale="log", xlabel="moyenne du compté et du vrai (personnes, échelle log)",
       ylabel="(compté − vrai) / moyenne, en %",
       title=f"95 % des images tombent entre {ba['low'] * 100:+.0f} % et {ba['high'] * 100:+.0f} % ({ba['n']} images ≥ 5 personnes)")
ax.legend(loc="upper center", bbox_to_anchor=(.5, -.16), ncol=3)
plt.show()
pd.DataFrame({CAM[c][0]: {k: v for k, v in stats.bland_altman(big[big.camera == c].vrai, big[big.camera == c]["compté"]).items()
                          if k in ("n", "bias", "low", "high")} for c in CAM}).T.rename(
    columns={"n": "images", "bias": "biais", "low": "limite basse", "high": "limite haute"}).astype({"images": int})"""),
md("""**Lecture.** La différence est relative : elle est divisée par la moyenne des deux comptes, parce que l'erreur absolue grandit avec la foule. Ce biais diffère un peu de S3, qui divise par le compte vrai. Le biais est l'écart moyen. Les limites d'accord encadrent 95 % des images si l'écart suit une loi normale. **Sur une image prise au hasard, on peut donc se tromper d'autant**, même si la médiane est bonne."""),

md("## 4. Le gain de l'étape 1.8 est-il réel ?"),
code("""before_rule = lambda f: 0.25                                     # tiles of 1 280 px, threshold 0.25 everywhere (before 1.8)
old = study.images(s, list(big.file), config="yolo26n-tiles1280", conf_of=before_rule).set_index("file")
new = big.set_index("file")
e_old, e_new = old.loc[new.index, "erreur rel."], new["erreur rel."]
w = stats.wilcoxon(e_old, e_new)
diff = (e_old - e_new).to_numpy()
m, lo, hi = stats.bootstrap_ci(diff, np.median)
print(f"Erreur relative médiane : {e_old.median():.1%} avant, {e_new.median():.1%} après, sur {len(new)} images ≥ 5")
print(f"Gain médian par image : {m:.1%} [IC 95 % {lo:.1%} ; {hi:.1%}]")
print(f"Wilcoxon apparié : n = {w['n']} paires non nulles, z = {w['z']:.2f}, p = {w['p']:.2g}")
print(f"Images améliorées : {(diff > 0).sum()}, dégradées : {(diff < 0).sum()}, égales : {(diff == 0).sum()}")

fig, ax = plt.subplots(figsize=(5.6, 5.4))
top = max(e_old.max(), e_new.max()) * 100 * 1.05
ax.plot([0, top], [0, top], color=INK, lw=1)
for c, (name, col) in CAM.items():
    k = new.camera == c
    ax.scatter(e_old[k] * 100, e_new[k] * 100, s=26, color=col, alpha=.85, edgecolor="white", lw=.5, label=name)
ax.text(top * .62, top * .1, "mieux après", color=MUTED)
ax.text(top * .08, top * .85, "moins bien après", color=MUTED)
ax.set(xlim=(0, top), ylim=(0, top), aspect="equal", xlabel="erreur avant l'étape 1.8 (%)", ylabel="erreur avec le service (%)",
       title="Chaque point est une image de la moitié test")
ax.legend(loc="upper left", bbox_to_anchor=(0, .78))
plt.show()"""),
code("""grz = big[big.camera == "GRZ"].file.tolist()
e35 = study.images(s, grz, conf_of=lambda f: 0.35).set_index("file")["erreur rel."]
e25 = big.set_index("file").loc[grz, "erreur rel."]
w = stats.wilcoxon(e35, e25)
print(f"Grizzly, 0,35 puis 0,25 : erreur médiane {e35.median():.1%} puis {e25.median():.1%} sur {len(grz)} images ; "
      f"Wilcoxon n = {w['n']}, p = {w['p']:.2g}")"""),
md("""**Lecture.** Le test de Wilcoxon apparié compare les deux réglages **sur les mêmes images**. Il demande si l'amélioration est trop régulière pour venir du hasard. L'intervalle du gain médian dit de combien.

Le second test porte sur le seuil de Grizzly, passé de 0,35 à 0,25 (fiche 0042). Sur les 18 images de Grizzly à au moins 5 personnes, la moitié ne change pas du tout. Il reste trop peu de paires pour conclure : un p au-dessus de 0,05 veut dire « pas démontré », pas « pas de différence ». Le choix de 0,25 repose sur la règle de réglage et sur la mesure par zone, pas sur ce test."""),

md("## 5. Par zone"),
code("""zt = study.zones(s, test)
zt = zt[zt.jour]
status = {z: r["status"] for z, r in study.zone_status(s, study.STUDIED, s["conf"]).items()}   # YOLO26n (ADR 0042), not the zones file
names = {z["id"]: z["name"].split(" : ")[0] for c in s["cams"].values() for z in c["zones"]}
out = []
for z, d in zt.groupby("zone", sort=False):
    b = d[d.vrai >= 5]
    err = (b["compté"] - b.vrai).abs() / b.vrai
    v, lo, hi = stats.bootstrap_ci(err.to_numpy(), np.median) if len(b) else (np.nan,) * 3
    bias, blo, bhi = stats.bootstrap_ci(d[["vrai", "compté"]].to_numpy(), lambda a: a[:, 1].sum() / a[:, 0].sum() - 1)
    out.append({"zone": z, "nom": names[z], "statut": status[z], "images ≥ 5": len(b), "erreur médiane": v,
                "IC erreur": f"[{lo:.0%} ; {hi:.0%}]" if len(b) else "—", "biais total": bias, "IC biais": f"[{blo:+.0%} ; {bhi:+.0%}]",
                "Spearman ρ": stats.spearman(d.vrai, d["compté"]), "vrais": d.vrai.sum()})
pd.DataFrame(out).set_index("zone").sort_index()"""),
md("""**Lecture.** Les statuts de la fiche 0042 ont été mesurés sur toutes les images de jour de la séance B. Ici, on ne regarde que la moitié test, avec l'incertitude. Une zone « comptée » dont l'intervalle d'erreur dépasse 20 % reste fragile. A2 est en tendance : son biais négatif doit se retrouver ici.

G3 n'apparaît pas : elle est retirée du service et de l'évaluation."""),
code("""def plan(ax, short, color_of=None, label=True):
    cam = s["cams"][ev.CAMERA[short]]
    w, h = cam["image_size"]
    colors = {"comptée": "#4f8a5b", "tendance": "#d49a2a", "retirée": "#9a948c"}
    for z in cam["zones"]:
        poly = np.array(z["polygon"] + [z["polygon"][0]], float)
        st = status[z["id"]]
        ax.fill(poly[:, 0] / w, poly[:, 1] / h, color=(color_of or colors)[st], alpha=.18 if color_of is None else 0, lw=0)
        ax.plot(poly[:, 0] / w, poly[:, 1] / h, color=colors[st] if color_of is None else MUTED, lw=1)
    if label:
        k = w / 600                                        # label at the point deepest inside the zone's largest part
        for zid in dict.fromkeys(z["id"] for z in cam["zones"]):
            part = max((z for z in cam["zones"] if z["id"] == zid), key=lambda z: z.get("area_px", 0))
            m = Image.new("L", (int(w / k) + 5, int(h / k) + 5), 0)      # a blank border, so the edges erode too
            ImageDraw.Draw(m).polygon([(x / k + 2, y / k + 2) for x, y in part["polygon"]], fill=255)
            while True:
                smaller = m.filter(ImageFilter.MinFilter(3))
                if not np.array(smaller).any():
                    break
                m = smaller
            ys, xs = np.nonzero(np.array(m))
            ax.text((xs.mean() - 2) * k / w, (ys.mean() - 2) * k / h, zid[-2:], ha="center", va="center", fontsize=9,
                    fontweight="bold", color=INK)
    ax.set(xlim=(0, 1), ylim=(1, 0), aspect=h / w, xticks=[], yticks=[])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)

fig, axes = plt.subplots(3, 1, figsize=(10, 6.2))
for ax, c in zip(axes, CAM):
    plan(ax, c)
    ax.set_title(f"{CAM[c][0]} : plan des zones (sans l'image)", fontsize=10)
fig.legend(handles=[Line2D([], [], color=col, lw=6, alpha=.5, label=l) for l, col in
                    (("comptée", "#4f8a5b"), ("tendance", "#d49a2a"), ("retirée", "#9a948c"))],
           loc="lower center", ncol=3)
plt.tight_layout(rect=(0, .05, 1, 1))
plt.show()"""),
code("""rows = []
for key, cam in s["cams"].items():
    w, h = cam["image_size"]
    k = 8                                                   # 1/8 of the panorama is enough to see an overlap
    layers = {}
    for z in cam["zones"]:
        m = layers.setdefault(z["id"], Image.new("1", (w // k, h // k), 0))
        ImageDraw.Draw(m).polygon([(x / k, y / k) for x, y in z["polygon"]], fill=1)
    stack = np.stack([np.array(m, bool) for m in layers.values()])
    rows.append({"caméra": key, "zones": len(layers), "pixels dans 2 zones ou plus": int((stack.sum(0) >= 2).sum()),
                 "part de la surface des zones": (stack.sum(0) >= 2).sum() / max(stack.any(0).sum(), 1)})
pd.DataFrame(rows).set_index("caméra")"""),
md("""**Contrôle.** Deux zones qui se chevauchent compteraient la même personne deux fois. Ce n'est pas le cas dans le code : une personne va à la **première** zone listée. Mais un chevauchement voudrait dire que deux décisions portent sur le même terrain. Le contrôle est fait au huitième de la résolution, ce qui suffit à voir un chevauchement de plus de quelques pixels."""),
code("""pts_all = study.points(s, [f for f in test if s["gt"][f]["moment"] in ev.OPERATING], keep_removed=True)
fig, axes = plt.subplots(1, 3, figsize=(13, 4.4), gridspec_kw={"width_ratios": [5, 4, 3]})
for ax, c in zip(axes, CAM):
    ids = list(dict.fromkeys(z["id"] for z in s["cams"][ev.CAMERA[c]]["zones"]))
    ids.sort()
    rows_, cols_ = ids + ["fausse détection"], ids + ["oubliée"]
    M = np.zeros((len(rows_), len(cols_)), int)
    for f, r in pts_all.items():
        if f[:3] != c:
            continue
        found = {i: j for i, j, _ in r["pairs"]}
        used = set(found.values())
        for i, p in enumerate(r["people"]):
            M[ids.index(p["z"]), ids.index(r["dets"][found[i]]["z"]) if i in found else -1] += 1
        for j, d in enumerate(r["dets"]):
            if j not in used:
                M[-1, ids.index(d["z"])] += 1
    share = M / np.maximum(np.vstack([M[:-1].sum(1, keepdims=True), [[1]]]), 1)
    ax.imshow(np.where(np.arange(len(rows_))[:, None] < len(ids), share, 0), cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for (i, j), v in np.ndenumerate(M):
        if v:
            ax.text(j, i, v, ha="center", va="center", fontsize=8, color="white" if i < len(ids) and share[i, j] > .55 else INK)
    ax.set_xticks(range(len(cols_)), [x.split("-")[-1] if "-" in x else x for x in cols_], rotation=0, fontsize=8)
    ax.set_yticks(range(len(rows_)), [x.split("-")[-1] if "-" in x else x for x in rows_], fontsize=8)
    ax.set(xlabel="zone attribuée par le service", ylabel="zone vraie" if c == "ARC" else "", title=CAM[c][0])
    ax.grid(False)
plt.suptitle("Chaque personne retrouvée tombe-t-elle dans sa zone ? (moitié test, séance B, de jour)", x=.01, ha="left",
             fontweight="bold")
plt.tight_layout()
plt.show()"""),
md("""**Lecture.** Une ligne est une zone vraie, une colonne la zone où le service range la détection appariée. La diagonale est juste ; la dernière colonne compte les personnes oubliées ; la dernière ligne compte les détections sans personne vraie, rangées par zone. La couleur est la part de la ligne.

Une personne peut changer de zone quand ses pieds sont près d'une frontière : la détection place les pieds au bas de la boîte, l'annotation au point au sol. G3 y figure pour mémoire, même si le service ne la compte plus."""),

md("## 6. Les boîtes sont-elles au bon endroit ?"),
code("""dayB = [f for f in test if s["gt"][f]["moment"] in ev.OPERATING and f in s["truth"]]
pts = study.points(s, dayB)
greedy = sum(sum(quality.match(r["people"], [d["box"] + [d["conf"]] for d in r["dets"]])[0]) for r in pts.values())
optimal = sum(len(r["pairs"]) for r in pts.values())
print(f"{len(pts)} images de jour de la séance B dans la moitié test ; appariement optimal : {optimal} paires, "
      f"glouton (le plus proche d'abord) : {greedy} paires ({(optimal - greedy) / greedy:+.1%})")
by_cam = study.prf_by(pts, lambda f, x: CAM[f[:3]][0])
tot = study.prf_by(pts, lambda f, x: "Ensemble")
pd.concat([by_cam, tot])"""),
md("""**Méthode.** Une détection et une personne vraie peuvent former une paire si les pieds détectés (le bas de la boîte) sont à moins de max(8 px ; 0,7 × la hauteur de la personne) des pieds annotés. Parmi ces paires, on garde un appariement un à un, le **plus grand possible**, puis le plus serré. Chaque groupe de paires possibles est résolu exactement par la méthode hongroise.

L'appariement glouton du notebook 01 prend d'abord la paire la plus proche. Il donne presque le même nombre de paires : les chiffres des cartes de qualité restent valables.

**Limite.** La vérité terrain vient de YOLO26x, corrigé par l'agent (fiche 0037). Une personne oubliée par les deux modèles n'est vue nulle part : le rappel est sans doute un peu surestimé. Inversement, une vraie personne oubliée à l'annotation compte ici comme une fausse détection."""),
code("""by_h = study.prf_by(pts, lambda f, x: study.height_bin(x["h"]))
by_h = by_h.loc[[study.height_bin(lo + .1) for lo, _ in study.HEIGHT_BINS if study.height_bin(lo + .1) in by_h.index]]
by_z = study.prf_by(pts, lambda f, x: x["z"])
fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 3.8), gridspec_kw={"width_ratios": [5, 8]})
for ax, t_, title in ((a1, by_h, "Selon la hauteur de la personne (px du panorama)"), (a2, by_z, "Selon la zone")):
    x = np.arange(len(t_))
    for k, (col, off) in {"rappel": ("#3b6ea5", -.2), "précision": ("#c0703c", 0), "F1": (INK, .2)}.items():
        ax.bar(x + off, t_[k], width=.2, color=col, label=k)
    ax.set_xticks(x, [i.split("-")[-1] if i.startswith(("ARC", "GRZ", "MTB")) else i for i in t_.index])
    ax.set(ylim=(0, 1.05), title=title)
    ax.axhline(.85, color=MUTED, lw=.8, ls="--")
    ax.text(-.45, .86, "0,85", color=MUTED, fontsize=8, ha="left", va="bottom")
fig.legend(*a1.get_legend_handles_labels(), loc="upper center", ncol=3, bbox_to_anchor=(.5, 1.06))
plt.tight_layout()
plt.show()
pd.concat({"hauteur": by_h, "zone": by_z})"""),
code("""grid = [round(v, 2) for v in np.arange(0.05, 0.91, 0.05)]
curves = {c: [] for c in CAM}
for conf in grid:
    p = study.points(s, dayB, conf_of=lambda f, conf=conf: conf)
    for c in CAM:
        r = study.prf_by({f: v for f, v in p.items() if f[:3] == c}, lambda f, x, c=c: c).iloc[0]
        curves[c].append((conf, r["rappel"], r["précision"]))
fig, ax = plt.subplots(figsize=(7.4, 5.6))
for c, (name, col) in CAM.items():
    a = np.array(curves[c])
    ax.plot(a[:, 1], a[:, 2], color=col, lw=1.6, label=name)
    k = int(np.argmin(np.abs(a[:, 0] - s["conf"][c])))
    ax.scatter(a[k, 1], a[k, 2], s=60, color=col, edgecolor=INK, zorder=3)
    ax.annotate(f"seuil {a[k, 0]:.2f}", (a[k, 1], a[k, 2]), xytext=(6, -12), textcoords="offset points", fontsize=8, color=col)
    f1 = 2 * a[:, 1] * a[:, 2] / (a[:, 1] + a[:, 2])
    print(f"{name}: F1 max {np.nanmax(f1):.3f} au seuil {a[np.nanargmax(f1), 0]:.2f} ; au seuil du service {f1[k]:.3f}")
ax.set(xlim=(0.3, 1), ylim=(0.3, 1), aspect="equal", xlabel="rappel (personnes retrouvées)", ylabel="précision (détections justes)",
       title="Précision et rappel selon le seuil de confiance")
ax.legend(loc="lower left")
plt.show()"""),
md("""**Lecture.** Chaque courbe parcourt les seuils de 0,05 à 0,90 ; le point marque le seuil du service. Ce seuil n'est pas celui du meilleur F1, et c'est voulu : il a été réglé pour que le **total** soit juste (biais proche de zéro), pas pour que chaque boîte le soit. Quand les oublis et les fausses détections se compensent, le compte est juste, même si une partie des boîtes est fausse."""),
code("""rel = np.array([d / max(r["people"][i]["h"], 1) for r in pts.values() for i, _, d in r["pairs"]])
fig, ax = plt.subplots(figsize=(7, 3.6))
xs = np.sort(rel)
ax.plot(xs, np.arange(1, len(xs) + 1) / len(xs), color=INK, lw=1.6)
for qv, ls in ((.5, "-"), (.9, "--")):
    v = np.quantile(rel, qv)
    ax.axvline(v, color=MUTED, lw=.8, ls=ls)
    ax.text(v, .05 if qv == .5 else .15, f" {int(qv * 100)} % des paires : ≤ {v:.2f} h", color=MUTED, fontsize=9)
ax.set(xlim=(0, .75), ylim=(0, 1), xlabel="distance entre pieds détectés et pieds vrais, en hauteurs de personne",
       ylabel="part des paires (cumulée)", title=f"Les pieds détectés tombent près des vrais ({len(rel)} paires)")
plt.show()"""),
md("""**Lecture.** La distance est divisée par la hauteur de la personne, pour comparer un skieur proche et un skieur lointain. Une distance de quelques dixièmes de hauteur suffit à garder la personne dans sa zone, sauf tout près d'une frontière. C'est aussi la raison de la marge d'une personne autour des zones (fiche 0042)."""),

md("## 7. Où le modèle se trompe-t-il ?"),
code("""allB = [f for f in s["truth"] if s["gt"][f]["moment"] in ev.OPERATING]
pB = study.points(s, allB)
def smooth(a, k=3):
    g = np.exp(-0.5 * (np.arange(-3 * k, 3 * k + 1) / k) ** 2)
    g /= g.sum()
    a = np.apply_along_axis(lambda r: np.convolve(r, g, "same"), 0, a)
    return np.apply_along_axis(lambda r: np.convolve(r, g, "same"), 1, a)
fig, axes = plt.subplots(3, 2, figsize=(13, 6.6))
for row, c in zip(axes, CAM):
    w, h = s["cams"][ev.CAMERA[c]]["image_size"]
    bins = (int(48 * min(w / h, 8)), 48)
    miss, fp = [], []
    for f, r in pB.items():
        if f[:3] != c:
            continue
        W, H = r["size"]
        found = {i for i, _, _ in r["pairs"]}
        used = {j for _, j, _ in r["pairs"]}
        miss += [(p["foot_x"] / W, p["foot_y"] / H) for i, p in enumerate(r["people"]) if i not in found]
        fp += [(d["foot_x"] / W, d["foot_y"] / H) for j, d in enumerate(r["dets"]) if j not in used]
    for ax, pts_, title, cmap in ((row[0], miss, "personnes oubliées", "Blues"), (row[1], fp, "fausses détections", "Oranges")):
        a = np.array(pts_)
        H2, _, _ = np.histogram2d(a[:, 1], a[:, 0], bins=(bins[1], bins[0]), range=((0, 1), (0, 1)))
        D = smooth(H2)
        ax.imshow(np.ma.masked_less(D, .04 * D.max()), extent=(0, 1, 1, 0), cmap=cmap, aspect=h / w, vmin=0, vmax=D.max())
        plan(ax, c, color_of={"comptée": "none", "tendance": "none", "retirée": "none"}, label=False)
        ax.set_title(f"{CAM[c][0]} : {len(a)} {title}", fontsize=10)
plt.suptitle(f"Où sont les erreurs ({len(pB)} images de jour de la séance B, sans l'image)", x=.01, ha="left", fontweight="bold")
plt.tight_layout()
plt.show()"""),
md("""**Lecture.** Ces cartes utilisent toutes les images de jour de la séance B, pas seulement la moitié test : elles décrivent, elles ne jugent pas. La couleur est la densité des erreurs, lissée ; le trait est le contour des zones. Une tache d'oublis là où les skieurs sont petits (loin, en haut de l'image) dit qu'il faut plus de pixels. Une tache de fausses détections au même endroit à chaque image signale un objet fixe pris pour une personne : piquet, siège, conifère."""),

md("## 8. Robustesse : l'erreur dépend-elle des conditions ?"),
code("""fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), sharey=True)
tests = []
order = {"moment": ["matin", "midi", "apres-midi"], "affluence": ["basse", "moyenne", "haute"], "camera": list(CAM)}
for ax, col in zip(axes, order):
    groups = [g for g in order[col] if g in set(big[col])]
    data = [big[big[col] == g]["erreur rel."].to_numpy() * 100 for g in groups]
    ax.boxplot(data, widths=.5, showfliers=False, medianprops={"color": INK}, boxprops={"color": MUTED},
               whiskerprops={"color": MUTED}, capprops={"color": MUTED})
    rng = np.random.default_rng(0)
    for i, d in enumerate(data, 1):
        ax.scatter(i + rng.uniform(-.12, .12, len(d)), d, s=14, color="#3b6ea5", alpha=.6, edgecolor="none")
    ax.set_xticks(range(1, len(groups) + 1), [CAM[g][0] if g in CAM else g.replace("apres", "après") for g in groups])
    r = stats.permutation_test(big["erreur rel."].to_numpy(), big[col].to_numpy())
    tests.append({"facteur": col, "groupes": r["groups"], "images": r["n"], "H": r["h"], "p (permutation)": r["p"]})
    ax.set_title(f"selon {'la caméra' if col == 'camera' else 'le ' + col if col == 'moment' else 'l’affluence'}")
axes[0].set_ylabel("erreur relative par image (%)")
plt.suptitle(f"Erreur par image, moitié test ({len(big)} images ≥ 5 personnes)", x=.01, ha="left", fontweight="bold")
plt.tight_layout()
plt.show()
tt = pd.DataFrame(tests).set_index("facteur").sort_values("p (permutation)")
k = len(tt)
tt["p corrigé (Holm)"] = np.minimum(1, np.maximum.accumulate([p * (k - i) for i, p in enumerate(tt["p (permutation)"])]))
tt"""),
md("""**Lecture.** Le test de Kruskal-Wallis demande si l'erreur diffère entre les groupes. Sa p-valeur vient de 5 000 permutations des étiquettes, sans hypothèse de loi. La correction de Holm tient compte des trois tests faits à la fois.

**Limite.** La météo n'est pas notée pour les images de référence : on ne peut pas tester son effet. Les groupes comptent une vingtaine d'images : un effet modéré passerait inaperçu."""),
code("""pd.DataFrame({CAM[c][0]: {"images": int((night.camera == c).sum()),
                         "détections en trop par image": (night[night.camera == c]["compté"] - night[night.camera == c].vrai).clip(lower=0).mean(),
                         "personnes vraies": int(night[night.camera == c].vrai.sum())} for c in CAM}).T.astype({"images": int, "personnes vraies": int})"""),
md("**Hors des heures d'exploitation (S5),** caméra par caméra. Les personnes vraies sont surtout des skieurs du crépuscule et du personnel."),

md("## 9. Ce qu'il faut retenir"),
md("""Écrit après lecture des résultats ci-dessus (moitié test, réglages du service).

1. **Les cinq seuils tiennent.** S1, S3, S4 et S5 tiennent même à la borne défavorable de leur intervalle. **S2 non** : sur 15 images seulement, son intervalle monte à 1,87 pour une limite de 1,5. Il faut plus d'images presque vides pour l'affirmer.
2. **Le compte suit le vrai.** Spearman 0,995 et R² sur y = x de 0,98 sur l'ensemble, au moins 0,94 par caméra. Le service classe donc bien les moments calmes et chargés, et sans biais d'échelle.
3. **Mais une image isolée peut se tromper de ±30 %.** Le biais de Bland-Altman est nul (−0,3 %), et les limites d'accord sont −29 % et +28 %. Le chiffre est juste en moyenne et dans le temps, pas à coup sûr sur chaque image. C'est cohérent avec un outil d'aide à la décision, pas de sécurité.
4. **Le gain de l'étape 1.8 est démontré.** L'erreur médiane passe de 16,7 % à 8,1 % sur les mêmes images (Wilcoxon p = 4·10⁻⁵ ; 47 images améliorées, 16 dégradées). Le passage de Grizzly à 0,25, lui, n'est pas démontré sur la moitié test (p = 0,26) : trop peu d'images changent.
5. **Par zone :**
   - **A2 est bien en tendance :** biais −28 % [−39 % ; −18 %].
   - **A1 (+11,5 % [+7 % ; +16 %]) et M1 (−13 % [−18 % ; −8 %]) sont à surveiller :** leur intervalle touche la limite de 15 % du statut « comptée ».
6. **Les erreurs ne viennent pas d'une mauvaise zone.** Sur 6 228 personnes retrouvées, 3 seulement tombent dans une autre zone que la leur. Les zones ne se chevauchent pas (au plus 0,3 % de surface commune). Les erreurs sont des oublis et des fausses détections.
7. **Le total est juste parce que les erreurs se compensent.** Précision 0,81, rappel 0,83 : environ une boîte sur cinq est fausse et une personne sur six est oubliée. Le rappel tombe à 43 % sous 10 px de haut et dépasse 88 % au-dessus de 40 px. Les pieds détectés sont à 0,02 hauteur de personne des vrais en médiane.
8. **Où se trompe-t-il :**
   - **Arcabulle :** des oublis au centre, autour de l'arrivée du télésiège (A2 perd presque une personne sur deux), et des fausses détections sur le plateau du sommet (A1).
   - **Grizzly :** deux foyers d'oublis, l'un dans G2 et l'autre dans G1 près de la gare, et un foyer fixe de fausses détections dans G2.
   - **Mont-Blanc :** des oublis en bas à gauche, près de la gare, et des fausses détections en haut de la pente.
9. **Pas d'effet démontré du moment, de l'affluence ou de la caméra** (p corrigé 0,49), avec une puissance faible : une vingtaine d'images par groupe.

**Suite logique :**
- **Un modèle plus gros (YOLO26s ou m) :** les oublis sont des personnes petites, et ce sont elles qu'il faut rattraper. Il serait jugé sur la même moitié test.
- **Un réentraînement ciblé (palier 3) :** les petits skieurs comme exemples positifs, les objets fixes (sièges garés, poteaux, conifères) comme négatifs."""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                                                "language_info": {"name": "python"}})
nbf.write(nb, "notebooks/02_statistiques.ipynb")
print("written")
