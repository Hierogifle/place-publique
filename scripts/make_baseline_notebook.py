"""Write notebooks/01_baseline.ipynb (step 1.5 to 1.7). Re-run: python scripts/make_baseline_notebook.py"""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# 01 · Baseline : YOLO26n pré-entraîné, sans fine-tuning (étapes 1.5 à 1.7)

**Question :** un détecteur COCO léger, sans réentraînement, compte-t-il les personnes des webcams des Arcs avec une erreur acceptable ?

- **Vérité terrain :** `data/reference/ground_truth.csv`, 240 images, comptées par zone v3 (fiches 0033 à 0037). Les personnes `incertain` comptent comme des personnes. Pour la séance B, vérité et prédictions sont comparées sur les seules parties de zones visibles pendant l'annotation (fiche 0039).
- **Seuil :** `docs/evaluation.md` § 3, écrit et commité avant tout lancement de modèle (fiche 0026). S1 à S5 sur la classe `personne`.
- **Modèle :** `yolo26n.pt` (COCO), classe `person`. Une détection compte dans la zone de ses pieds, comme la vérité terrain.
- **Configurations :** image entière réduite à 640 px (la baseline du plan), à 1 280 px, puis par tuiles de 1 280 px (la piste du palier suivant).
- **Seuil de confiance :** 0,25 (la valeur par défaut du modèle), fixé avant de voir les résultats. Le balayage plus bas est indicatif : un seuil choisi sur le jeu de référence serait optimiste.
- **Reproductibilité :** les images ne sont pas dans Git (droits, fiche 0021). `data/reference/manifest.csv` donne leur source et leur SHA-256. Les détections sont mises en cache dans `data/reference/baseline/` ; sans cache, le notebook relance le modèle (GPU conseillé)."""),
code("""import json, os, sys
from pathlib import Path
if Path.cwd().name == "notebooks":      # run from the repository root, whatever Jupyter chose
    os.chdir("..")
sys.path.insert(0, str(Path.cwd()))
import pandas as pd
from flowview import evaluate as ev

pd.set_option("display.precision", 3)
gt = ev.load_gt()
g = pd.DataFrame([{k: v for k, v in d.items() if k != "zones"} for d in gt.values()])
print(len(g), "images ;", int(g.true.sum()), "personnes dans les zones, dont", int(g.incertain.sum()), "incertaines")
g.groupby(["camera", "crowd_level"]).true.agg(["count", "median", "max"])"""),
code("""dets = {}
for name in ev.CONFIGS:
    path = ev.CACHE / f"{name}.json"
    if not path.exists():
        ev.CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ev.detect(name, sorted(gt))), encoding="utf-8")
    dets[name] = json.loads(path.read_text(encoding="utf-8"))
CONF = 0.25
preds = {name: ev.count(d, gt, CONF) for name, d in dets.items()}"""),
md("## Le tableau d'erreurs face au seuil"),
code("""rows = []
for name, p in preds.items():
    s = ev.scores(gt, p)
    rows.append({"configuration": name} | {k: v for k, v in s.items() if not k.startswith("n ")})
table = pd.DataFrame(rows).set_index("configuration")
verdict = table.apply(lambda col: col.map(lambda v: "✅" if ev.passes(col.name, v) else "❌"))
print("Images :", {k: v for k, v in ev.scores(gt, preds["yolo26n-640"]).items() if k.startswith("n ")})
pd.concat({"valeur": table, "seuil tenu": verdict}, axis=1)"""),
md("Seuils : S1 ≤ 20 % · S2 ≤ 1,5 · S3 entre −10 % et +10 % · S4 ≤ 25 % · S5 ≤ 0,5 détection par image de nuit."),
md("## Pourquoi : le rappel selon la taille des personnes (séance B, 15 657 personnes avec leur boîte)"),
code("""pd.concat({name: pd.DataFrame(ev.recall_by_height(d, CONF)).set_index("hauteur (px)")[["personnes", "rappel"]]
           for name, d in dets.items()}, axis=1)"""),
md("## Balayage du seuil de confiance (indicatif, meilleure configuration)"),
code("""best = "yolo26n-tiles1280"
pd.DataFrame([{"conf": c} | {k: v for k, v in ev.scores(gt, ev.count(dets[best], gt, c)).items() if not k.startswith("n ")}
              for c in (0.05, 0.10, 0.15, 0.20, 0.25, 0.35)]).set_index("conf")"""),
md("## Par strate et par zone (meilleure configuration, confiance 0,25)"),
code("""p = preds[best]
day = g[g.moment.isin(ev.OPERATING)].copy()
day["pred"] = day.file.map(lambda f: p[f]["pred"])
day["biais"] = (day.pred - day.true) / day.true.where(day.true >= 5)
print(day.groupby(["camera", "crowd_level"]).agg(images=("file", "count"), vrai=("true", "sum"), compte=("pred", "sum"),
                                                biais_median=("biais", "median")).to_string())
z = [{"zone": zn, "vrai": n, "compté": p[f]["zones"].get(zn, 0)} for f, d in gt.items() if d["moment"] in ev.OPERATING
     for zn, n in d["zones"].items()]
z = pd.DataFrame(z).groupby("zone").sum()
z["compté / vrai"] = z["compté"] / z["vrai"]
z"""),
md("## Étape 1.6 · Les 10 pires images (au moins 5 personnes, de jour)"),
code("""h = ev.median_height()
day["erreur relative"] = (day.pred - day.true).abs() / day.true
day["hauteur médiane (px)"] = day.file.map(h)
worst = day[day.true >= 5].sort_values("erreur relative", ascending=False).head(10)
worst[["file", "camera", "crowd_level", "moment", "true", "pred", "erreur relative", "hauteur médiane (px)"]]"""),
code("""ok = day[day.true >= 5]
print("Corrélation erreur relative / hauteur médiane (Spearman) :",
      round(ok["erreur relative"].rank().corr(ok["hauteur médiane (px)"].rank()), 2))"""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, "notebooks/01_baseline.ipynb")
print("written")
