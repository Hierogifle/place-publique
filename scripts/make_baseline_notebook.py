"""Write notebooks/01_baseline.ipynb (step 1.5 to 1.7). Re-run: python scripts/make_baseline_notebook.py"""
import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# 01 · Baseline : YOLO26n pré-entraîné, sans fine-tuning (étapes 1.5 à 1.8)

**Question :** un détecteur COCO léger, sans réentraînement, compte-t-il les personnes des webcams des Arcs avec une erreur acceptable ?

- **Vérité terrain :** `data/reference/ground_truth.csv`, 240 images, comptées par zone v3 (fiches 0033 à 0037). Les personnes `incertain` comptent comme des personnes. Pour la séance B, vérité et prédictions sont comparées sur les seules parties de zones visibles pendant l'annotation (fiche 0039). Depuis la fiche 0042, la zone G3 (pente au-dessus de la gare Grizzly), où le modèle ne sait pas compter, est retirée de la vérité comme des prédictions : tous les chiffres ci-dessous sont sans elle. La marge d'une personne autour des zones ne sert qu'au service ; elle n'est pas évaluée, car rien n'a été annoté au-delà des contours.
- **Seuil :** `docs/evaluation.md` § 3, écrit et commité avant tout lancement de modèle (fiche 0026). S1 à S5 sur la classe `personne`.
- **Modèle :** `yolo26n.pt` (COCO), classe `person`. Une détection compte dans la zone de ses pieds, comme la vérité terrain.
- **Configurations :** image entière réduite à 640 px (la baseline du plan), à 1 280 px, par tuiles de 1 280 px, puis par tuiles de 640 px agrandies deux fois et limitées aux zones (étape 1.8, fiche 0041).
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
md("Seuils : S1 ≤ 20 % · S2 ≤ 1,5 · S3 entre −10 % et +10 % · S4 ≤ 25 % · S5 ≤ 0,5 détection en trop par image hors exploitation (fiche 0041 ; avant, toute détection comptait comme fausse)."),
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
md("""## Étape 1.8 · Seuils réglés sur une moitié, mesurés sur l'autre (fiche 0041)

Les 240 images sont coupées en deux moitiés, une image sur deux dans chaque caméra × moment × niveau d'affluence. Les seuils sont choisis **sur la moitié réglage seulement** : un par caméra le jour, un seul hors des heures d'exploitation. Le verdict se lit **sur la moitié test**, que le réglage n'a pas vue.

S5 est montré deux fois. L'**ancien S5** comptait toute détection hors exploitation comme fausse. Or ces images comprennent le crépuscule, où il y a de vrais skieurs (MTB-69 : 21 personnes). Le **S5 adopté par Romuald** (fiche 0041) mesure l'excès sur le nombre vrai, avec le même seuil de 0,5."""),
code("""tune_files, test_files = ev.split(gt)
rows = []
for name in ("yolo26n-tiles1280", "yolo26n-tiles640x2"):
    d = dets[name]
    rule = lambda f: CONF
    rows.append((name, "0,25 partout", "test", ev.counted(d, gt, test_files, rule)))
    conf, off = ev.tune(d, gt, tune_files)
    for half, fs in (("réglage", tune_files), ("test", test_files)):
        rows.append((name, f"jour {conf}, hors heures {off}", half, ev.counted(d, gt, fs, ev.conf_rule(conf, off, gt))))
out = []
for name, rule, half, p in rows:
    s = ev.scores(gt, p)
    out.append({"configuration": name, "seuils": rule, "moitié": half}
               | {k: v for k, v in s.items() if not k.startswith("n ")}
               | {"ancien S5 (indicatif)": ev.detections_off_hours(gt, p)})
t = pd.DataFrame(out).set_index(["configuration", "seuils", "moitié"])
ok = lambda col: col.map(lambda v: "✅" if (ev.passes(col.name, v) if col.name in ev.THRESHOLDS else v <= 0.5) else "❌")  # ancien S5 : même seuil
print("Moitié test :", {k: v for k, v in ev.scores(gt, rows[0][3]).items() if k.startswith("n ")})
pd.concat({"valeur": t, "seuil tenu": t.apply(ok)}, axis=1)"""),
md("""**Lecture.** Avec des tuiles de 640 px agrandies deux fois, les skieurs lointains sont deux fois plus hauts pour le modèle, et le sous-comptage disparaît. Sur la moitié test, **les cinq seuils passent** ; l'ancien S5 échouerait, à cause des skieurs du crépuscule.

**Grizzly.** Avec G3, la règle choisissait 0,35 : ce seuil écartait les petits conifères de la pente, pris pour des skieurs. Sans G3 (fiche 0042), ces conifères ne comptent plus et la même règle choisit 0,25, que Romuald a adopté pour le service.

**Limite.** La moitié test ne compte qu'une quinzaine d'images à moins de 5 personnes : S2 y est fragile."""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, "notebooks/01_baseline.ipynb")
print("written")
