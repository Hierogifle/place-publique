"""Data of notebooks 04 and 05: every configuration judged on both families of measures, then logged in MLflow.

- counting: S1 to S5 (ADR 0026), thresholds tuned per camera on the tuning half with the ADR 0041 rule, judged on
  the test half, bootstrap intervals (flowview.compare);
- detection on boxes (flowview.detmetrics): precision, recall, F1, mean IoU at the operating thresholds, mAP50 and
  mAP50-95, on the day images of the test half (sessions A and B).

No webcam image is read for display or logged: only numbers.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pandas as pd

from flowview import boxes as bx
from flowview import compare, study
from flowview import detect_raw as dr
from flowview import detmetrics as dm
from flowview import evaluate as ev

EXPERIMENT = "flowview-rectangles"
X = "yolo26x-tiles640x2"
NAMES = ["yolo26n-640", "yolo26n-1280", "yolo26n-tiles1280", "yolo26n-tiles640x2", "yolo26s-tiles640x2",
         "yolo26m-tiles640x2", "rtdetr-l-tiles640x2", X]
INFO = compare.INFO | {X: ("YOLO26x", "tuiles de 640 px agrandies ×2 (source de la vérité terrain)")}
ev.CONFIGS.setdefault(X, ("models/yolo26x.pt", 1280, 640, True))


def setup() -> dict:
    s = study.setup()
    s["dets"][X] = {"config": X, "images": dr.merged(dr.load(bx.X640), ev.CACHE_CONF, 0.5)}
    s["boxes"] = bx.load()
    s["day_test"] = [f for f in s["test"] if s["gt"][f]["moment"] in ev.OPERATING]
    return s


def augmented(s: dict) -> dict:
    """The same study against the ground truth completed with the people the review saw without a point
    (flowview.boxes.proposed_additions): a sensitivity check, not the official truth."""
    import copy

    from flowview.zones import annotated_camera, load_zones, without_removed

    add = bx.proposed_additions(s["boxes"])
    boxes = copy.deepcopy(s["boxes"])
    gt = copy.deepcopy(s["gt"])
    cams = load_zones(ev.ZONES)
    for a in add:
        im = boxes["images"][a["file"]]
        im["boxes"].append(a | {"id": len(im["boxes"]), "point": [(a["box"][0] + a["box"][2]) / 2,
                                                                  (a["box"][1] + a["box"][3]) / 2]})
        cam = without_removed(cams[ev.CAMERA[a["file"][:3]]])
        cam = annotated_camera(cam) if im["session"] == "B" else cam
        if a["zone"] in {z["id"] for z in cam["zones"]}:
            g = gt[a["file"]]
            g["true"] += 1
            g["zones"][a["zone"]] = g["zones"].get(a["zone"], 0) + 1
    return s | {"gt": gt, "boxes": boxes, "rule": ev.conf_rule(s["conf"], s["conf_off"], gt), "additions": add}


def detection(s: dict, dets: dict[str, list], files: list[str], conf_of) -> dict:
    inputs = dm.image_inputs(s["boxes"], dets, files)
    out = dm.detection_metrics(inputs, conf_of)
    ci = dm.bootstrap(inputs, conf_of)
    out |= {"F1 IC": ci["F1"], "mAP50 IC": ci["mAP50"], "par hauteur": dm.by_height(inputs, conf_of),
            "rappel par IoU": dm.recall_at_iou(inputs, conf_of)}
    return out


def evaluate(s: dict, name: str) -> dict:
    """Counting (compare.evaluate: thresholds tuned on the tuning half) and box detection, both on the test half."""
    r = compare.evaluate(s, name)
    rule = ev.conf_rule(r["conf"], r["conf_off"], s["gt"])
    r["det"] = detection(s, s["dets"][name]["images"], s["day_test"], rule)
    return r


def table(results: dict[str, dict]) -> pd.DataFrame:
    rows = []
    for name, r in results.items():
        row = {"configuration": name, "modèle": INFO.get(name, (name, ""))[0], "entrée": INFO.get(name, (name, ""))[1]}
        for n, short in zip(compare.S_NAMES, ("S1", "S2", "S3", "S4", "S5")):
            row[short] = r["ci"][n][0]
            row[f"{short} IC"] = (r["ci"][n][1], r["ci"][n][2])
        row["seuils tenus"] = sum(ev.passes(n, r["ci"][n][0]) for n in compare.S_NAMES)
        row["tenus, IC compris"] = sum(ev.passes(n, r["ci"][n][1]) and ev.passes(n, r["ci"][n][2])
                                       for n in compare.S_NAMES)
        d = r["det"]
        row |= {k: d[k] for k in ("précision", "rappel", "F1", "IoU moyen", "mAP50", "mAP50-95")}
        row |= {"F1 IC": d["F1 IC"], "mAP50 IC": d["mAP50 IC"]}
        rows.append(row)
    return pd.DataFrame(rows).set_index("configuration")


def commit() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], check=False, capture_output=True,
                          text=True).stdout.strip()


def log_runs(results: dict[str, dict], step: str, tags: dict | None = None, params: dict | None = None,
             experiment: str = EXPERIMENT) -> dict[str, str]:
    """One MLflow run per configuration: thresholds, counting and detection metrics, per-image numbers (no image)."""
    import tempfile

    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    mlflow.set_tracking_uri(compare.MLFLOW_URI)
    mlflow.set_experiment(experiment)
    tab = table(results)
    ids = {}
    for name, r in results.items():
        row = tab.loc[name]
        with mlflow.start_run(run_name=name) as run:
            mlflow.set_tags({"étape": step, "commit": commit(), "jeu": "moitié test (fiche 0041)",
                             "vérité": "rectangles data/reference/boxes (un par point)"} | (tags or {}))
            p = {f"seuil {c}": v for c, v in r["conf"].items()} | {"seuil hors exploitation": r["conf_off"]}
            if name in ev.CONFIGS:
                w, imgsz, tile, _ = ev.CONFIGS[name]
                p |= {"poids": w, "imgsz": imgsz, "tuile": tile}
            mlflow.log_params(p | (params or {}).get(name, {}))
            m = {k: float(row[k]) for k in ("S1", "S2", "S3", "S4", "S5", "seuils tenus", "tenus, IC compris",
                                            "précision", "rappel", "F1", "IoU moyen", "mAP50", "mAP50-95")
                 if pd.notna(row[k])}
            for short in ("S1", "S2", "S3", "S4", "S5", "F1", "mAP50"):
                m[f"{short} IC bas"], m[f"{short} IC haut"] = map(float, row[f"{short} IC"])
            mlflow.log_metrics({k.replace("-", "_").replace(",", ""): v for k, v in m.items()})     # MLflow refuses commas
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / f"{name}_par_image.csv"
                r["images"].drop(columns=["météo"], errors="ignore").to_csv(path, index=False)
                mlflow.log_artifact(str(path))
                path = Path(d) / f"{name}_par_hauteur.csv"
                pd.DataFrame(r["det"]["par hauteur"]).to_csv(path, index=False)
                mlflow.log_artifact(str(path))
            ids[name] = run.info.run_id
    return ids
