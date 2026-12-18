"""Step 1.10 (ADR 0044): every detection configuration judged the same way, then logged in MLflow.

Same protocol for all: thresholds tuned per camera on the tuning half (ev.tune, ADR 0041), judged on the test half.
Counting (S1 to S5 with bootstrap intervals), detection (precision, recall, F1, AP50 and AP50-95 on session B) and
cost (time per image on GPU and CPU, parameters). No webcam image is read for display or logged anywhere.

    python -m flowview.compare timing [cpu|gpu]   measure the cost of every cached configuration
    python -m flowview.compare mlflow             log every configuration as an MLflow run
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from flowview import evaluate as ev
from flowview import stats, study

TIMING = ev.CACHE / "timing.json"
MLFLOW_URI = "sqlite:///mlflow.db"          # mlflow.db and mlruns/ stay out of Git (.gitignore)
EXPERIMENT = "flowview-comparaison"

# what each configuration is, for the tables (weights, input size and tiles are in ev.CONFIGS)
INFO = {
    "yolo26n-640": ("YOLO26n", "image entière, 640 px"),
    "yolo26n-1280": ("YOLO26n", "image entière, 1 280 px"),
    "yolo26n-tiles1280": ("YOLO26n", "tuiles de 1 280 px"),
    "yolo26n-tiles640x2": ("YOLO26n", "tuiles de 640 px agrandies ×2 (service)"),
    "yolo26s-tiles640x2": ("YOLO26s", "tuiles de 640 px agrandies ×2"),
    "yolo26m-tiles640x2": ("YOLO26m", "tuiles de 640 px agrandies ×2"),
    "rtdetr-l-tiles640x2": ("RT-DETR-l", "tuiles de 640 px agrandies ×2"),
}
S_NAMES = list(ev.THRESHOLDS)


def timing_files(s: dict) -> list[str]:
    """A fixed sample of the test half: per camera, the day image with the most people and a median one."""
    out = []
    for cam in ev.CAMERA:
        fs = sorted((f for f in s["test"] if f[:3] == cam and s["gt"][f]["moment"] in ev.OPERATING),
                    key=lambda f: s["gt"][f]["true"])
        out += [fs[-1], fs[len(fs) // 2]]
    return out


def measure(names: list[str], files: list[str], device: str) -> dict:
    """Seconds per image (model loaded and warmed up first) and number of parameters, per configuration."""
    import torch

    out = json.loads(TIMING.read_text(encoding="utf-8")) if TIMING.exists() else {}
    for name in names:
        model = ev.load_model(ev.CONFIGS[name][0])
        ev.detect(name, files[:1], device=device, model=model, quiet=True)          # warm-up
        if device != "cpu":
            torch.cuda.synchronize()
        t = time.perf_counter()
        ev.detect(name, files, device=device, model=model, quiet=True)
        if device != "cpu":
            torch.cuda.synchronize()
        sec = (time.perf_counter() - t) / len(files)
        params = sum(p.numel() for p in model.model.parameters())
        key = "gpu" if device != "cpu" else "cpu"
        out.setdefault(name, {}).update({f"s/image {key}": sec, "paramètres": params,
                                          "Mo": Path(ev.CONFIGS[name][0]).stat().st_size / 1e6,
                                          f"images chronométrées {key}": len(files)})
        print(f"{name} {key}: {sec:.2f} s/image, {params / 1e6:.1f} M paramètres", flush=True)
        del model
        if device != "cpu":
            torch.cuda.empty_cache()
    TIMING.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def thresholds_with_ci(img: pd.DataFrame) -> dict[str, tuple[float, float, float]]:
    """S1 to S5 on one configuration's per-image table, each with its bootstrap interval."""
    day = img[img.jour]
    big, small = day[day.vrai >= 5], day[day.vrai < 5]
    high = big[big.affluence == "haute"]
    night = img[~img.jour]
    vals = [(big["erreur rel."], np.median), (small["écart"].abs(), np.mean), (big["biais rel."], np.mean),
            (high["erreur rel."], np.median), ((night["compté"] - night["vrai"]).clip(lower=0), np.mean)]
    return {n: stats.bootstrap_ci(v.to_numpy(), f) for n, (v, f) in zip(S_NAMES, vals)}


def evaluate(s: dict, name: str) -> dict:
    """Everything about one configuration, its thresholds tuned on the tuning half and judged on the test half."""
    gt = s["gt"]
    conf, off = ev.tune(s["dets"][name], gt, s["tune"])
    rule = ev.conf_rule(conf, off, gt)
    img = study.images(s, s["test"], config=name, conf_of=rule)
    ci = thresholds_with_ci(img)
    day_test = [f for f in s["test"] if gt[f]["moment"] in ev.OPERATING]
    pts = study.points(s, day_test, conf_of=rule, config=name)
    prf = study.prf_by(pts, lambda f, x: "tout").iloc[0]
    ap_in = study.ap_inputs(s, day_test, config=name)
    ap50 = stats.bootstrap_ap(ap_in, 0.5)
    ap = stats.average_precision(ap_in)
    return {"config": name, "conf": conf, "conf_off": off, "images": img, "ci": ci, "points": pts,
            "précision": prf["précision"], "rappel": prf["rappel"], "F1": prf["F1"],
            "AP50": ap50, "AP50-95": float(np.mean(list(ap.values()))), "ap_inputs": ap_in}


def table(results: dict[str, dict], timing: dict) -> pd.DataFrame:
    """One row per configuration: what it is, counting, detection and cost."""
    rows = []
    for name, r in results.items():
        model, how = INFO[name]
        row = {"configuration": name, "modèle": model, "entrée": how}
        for n, short in zip(S_NAMES, ("S1", "S2", "S3", "S4", "S5")):
            row[short] = r["ci"][n][0]
            row[f"{short} IC"] = (r["ci"][n][1], r["ci"][n][2])
        row["seuils tenus"] = sum(ev.passes(n, r["ci"][n][0]) for n in S_NAMES)
        row["tenus, IC compris"] = sum(ev.passes(n, r["ci"][n][1]) and ev.passes(n, r["ci"][n][2]) for n in S_NAMES)
        row |= {"précision": r["précision"], "rappel": r["rappel"], "F1": r["F1"], "AP50": r["AP50"][0],
                "AP50 IC": r["AP50"][1:], "AP50-95": r["AP50-95"]}
        t = timing.get(name, {})
        row |= {"s/image GPU": t.get("s/image gpu", np.nan), "s/image CPU": t.get("s/image cpu", np.nan),
                "M paramètres": t.get("paramètres", np.nan) / 1e6}
        rows.append(row)
    return pd.DataFrame(rows).set_index("configuration")


def paired_vs(results: dict[str, dict], ref: str = study.STUDIED) -> pd.DataFrame:
    """Each configuration against the reference, image by image (relative error, day, >= 5 people), Holm-corrected."""
    base = results[ref]["images"].set_index("file")["erreur rel."]
    rows = []
    for name, r in results.items():
        if name == ref:
            continue
        e = r["images"].set_index("file")["erreur rel."]
        both = pd.concat([e, base], axis=1, keys=["c", "ref"]).dropna()
        w = stats.wilcoxon(both["c"].to_numpy(), both["ref"].to_numpy())
        d, lo, hi = stats.bootstrap_ci((both["c"] - both["ref"]).to_numpy(), np.median)
        rows.append({"configuration": name, "images": len(both), "écart médian d'erreur": d, "IC bas": lo,
                     "IC haut": hi, "meilleure": int((both["c"] < both["ref"]).sum()),
                     "moins bonne": int((both["c"] > both["ref"]).sum()), "p": w["p"]})
    df = pd.DataFrame(rows).set_index("configuration")
    df["p corrigé (Holm)"] = stats.holm(df["p"].to_numpy())
    return df


def log_mlflow(results: dict[str, dict], timing: dict) -> list[str]:
    """One MLflow run per configuration: parameters, metrics and the per-image numbers (no image)."""
    import os
    import tempfile

    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment(EXPERIMENT)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], check=False, capture_output=True,
                            text=True).stdout.strip()
    tab = table(results, timing)
    ids = []
    for name, r in results.items():
        weights, imgsz, tile, zones_only = ev.CONFIGS[name]
        with mlflow.start_run(run_name=name) as run:
            mlflow.set_tags({"étape": "1.10", "fiche": "0044", "commit": commit, "jeu": "moitié test (fiche 0041)"})
            mlflow.log_params({"poids": weights, "imgsz": imgsz, "tuile": tile, "tuiles des zones seulement": zones_only,
                               **{f"seuil {c}": v for c, v in r["conf"].items()}, "seuil hors exploitation": r["conf_off"]})
            row = tab.loc[name]
            metrics = {k: float(row[k]) for k in ("S1", "S2", "S3", "S4", "S5", "seuils tenus", "précision", "rappel",
                                                  "F1", "AP50", "AP50-95", "s/image GPU", "s/image CPU",
                                                  "M paramètres") if pd.notna(row[k])}
            for short in ("S1", "S2", "S3", "S4", "S5", "AP50"):
                metrics[f"{short} IC bas"], metrics[f"{short} IC haut"] = map(float, row[f"{short} IC"])
            mlflow.log_metrics({k.replace("/", " par ").replace("'", ""): v for k, v in metrics.items()})
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / f"{name}_par_image.csv"
                r["images"].drop(columns=["météo"]).to_csv(path, index=False)
                mlflow.log_artifact(str(path))
            ids.append(run.info.run_id)
    return ids


def main(argv: list[str]) -> int:
    if argv and argv[0] == "timing":
        s = study.setup()
        device = "cpu" if argv[1:] == ["cpu"] else "0"
        measure([n for n in INFO if n in s["dets"]], timing_files(s), device)
        return 0
    if argv == ["mlflow"]:
        s = study.setup()
        timing = json.loads(TIMING.read_text(encoding="utf-8")) if TIMING.exists() else {}
        results = {n: evaluate(s, n) for n in INFO if n in s["dets"]}
        print(log_mlflow(results, timing))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
