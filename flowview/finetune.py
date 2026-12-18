"""Step 3b of notebook 05: fine-tuning YOLO26s on our boxes, its training hyperparameters searched by Optuna.

Fine-tuning: start from the COCO weights (the model already knows what a person is) and keep training on our tiles,
so that it adapts to far-away skiers on snow, chairlifts and conifers. Hyperparameter: a setting of the training
itself (learning rate, augmentation...), chosen before training, not learnt by it.

Search: each Optuna trial trains a few epochs and returns the best validation mAP50-95 (Ultralytics' fitness), on
the validation tiles only. A trial clearly below the others at the same epoch is stopped early (median pruner).
Why mAP50-95 here and not S1 to S5: the validation set is small (about 33 panoramas, 11 per camera), too few for
stable counting thresholds, but it holds thousands of boxes. Counting is judged once, at the end, on the test half.

The test half never enters: the dataset is built by flowview.train_set from the training and validation images only.

    python -m flowview.finetune search [n_trials] [epochs]   # Optuna study STUDY_NAME
    python -m flowview.finetune final [epochs]               # retrain with the best hyperparameters
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from flowview import train_set as ts

BASE = "models/yolo26s.pt"
RUNS = Path("data/reference/baseline/train")        # out of Git: weights, curves, and Ultralytics' plots
STUDY = "sqlite:///data/reference/baseline/optuna.db"
IMGSZ, BATCH, WORKERS = 1280, 2, 2                  # 640 px tiles enlarged twice, as in the service. Batch 4 peaked
                                                    # at 6.1 GB of GPU, too close to 8 GB with the live service (2 GB)
STUDY_NAME = "finetune-yolo26s-coco80"
SEARCH_FRACTION = 0.3                               # share of the training tiles seen by each Optuna trial (time)
FIXED = {"imgsz": IMGSZ, "batch": BATCH, "workers": WORKERS, "device": 0, "plots": False, "verbose": True,
         "seed": 0, "deterministic": False, "amp": True, "cache": False, "exist_ok": True, "patience": 100,
         "fliplr": 0.5, "flipud": 0.0, "degrees": 0.0, "translate": 0.1}


def data_yaml() -> str:
    """The dataset declared with COCO's 80 class names, our 'personne' being COCO's class 0 'person'.

    With a 1-class data.yaml, Ultralytics re-creates the classification layer of the head (its shape changes from 80
    to 1 output) and the model must learn again what a person is: a first trial did so and stood at mAP50-95 0.43
    after 2 epochs, against 0.68 for the untouched COCO weights. Keeping 80 outputs keeps that layer; the 79 other
    classes simply never appear in our labels. The service keeps 'classes: [0]'. New classes on Monday: their COCO
    index when COCO has them (e.g. dog), else appended after 79."""
    from ultralytics.utils import ROOT, YAML

    coco = YAML.load(ROOT / "cfg/datasets/coco.yaml")["names"]
    base = (ts.DATASET / "data.yaml").read_text(encoding="utf-8").split("names:")[0]
    out = ts.DATASET / "data_coco80.yaml"
    out.write_text(base + "names:\n" + "".join(f"  {i}: {n}\n" for i, n in coco.items()), encoding="utf-8")
    return str(out)


def space(trial) -> dict:
    """The searched hyperparameters, each explained in notebook 05."""
    return {"optimizer": trial.suggest_categorical("optimizer", ["SGD", "AdamW"]),
            "lr0": trial.suggest_float("lr0", 1e-4, 2e-2, log=True),
            "freeze": trial.suggest_categorical("freeze", [0, 10]),
            "mosaic": trial.suggest_float("mosaic", 0.0, 1.0),
            "scale": trial.suggest_float("scale", 0.0, 0.6),
            "hsv_v": trial.suggest_float("hsv_v", 0.0, 0.5)}


def train(params: dict, epochs: int, name: str, trial=None, base: str = BASE) -> dict:
    """Train once; returns the best validation metrics and the path of the best weights."""
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    from ultralytics import YOLO
    from ultralytics import settings as ul_settings

    ul_settings.update({"mlflow": False})                 # logged by us, in our experiment
    model = YOLO(base)
    if trial is not None:
        import optuna

        def report(trainer):
            fit = trainer.fitness or 0.0
            trial.report(float(fit), trainer.epoch)
            if trial.should_prune():
                trainer.stop = True
                trainer._pruned = True

        model.add_callback("on_fit_epoch_end", report)
    args = FIXED | params | {"data": data_yaml(), "epochs": epochs, "project": str(RUNS.resolve()),
                             "name": name, "close_mosaic": max(1, epochs // 5), "warmup_epochs": min(3, epochs // 4)}
    model.train(**args)
    trainer = model.trainer
    import pandas as pd

    res = pd.read_csv(Path(trainer.save_dir) / "results.csv")
    res.columns = [c.strip() for c in res.columns]
    best = res.loc[res["metrics/mAP50-95(B)"].idxmax()]
    out = {"mAP50-95": float(best["metrics/mAP50-95(B)"]), "mAP50": float(best["metrics/mAP50(B)"]),
           "précision": float(best["metrics/precision(B)"]), "rappel": float(best["metrics/recall(B)"]),
           "epoch": int(best["epoch"]), "epochs run": len(res), "weights": str(Path(trainer.save_dir) / "weights" / "best.pt"),
           "pruned": bool(getattr(trainer, "_pruned", False)), "curve": res["metrics/mAP50-95(B)"].tolist()}
    if trial is not None and out["pruned"]:
        import optuna
        raise optuna.TrialPruned()
    return out


def baseline_val() -> dict:
    """The COCO weights, not trained on our tiles, on the same validation tiles (the 'before' of the search)."""
    from ultralytics import YOLO

    m = YOLO(BASE).val(data=data_yaml(), imgsz=IMGSZ, batch=BATCH, device=0, plots=False,
                       verbose=False, classes=[0], project=str(RUNS.resolve()), name="base-val", exist_ok=True)
    return {"mAP50-95": float(m.box.map), "mAP50": float(m.box.map50), "précision": float(m.box.mp),
            "rappel": float(m.box.mr)}


def search(n_trials: int, epochs: int, seed: int = 20261218):
    import optuna

    study = optuna.create_study(study_name=STUDY_NAME, storage=STUDY, load_if_exists=True,
                                direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed),
                                pruner=optuna.pruners.MedianPruner(n_startup_trials=3, n_warmup_steps=2))
    if not study.trials:      # Ultralytics' defaults first, so the search starts from the usual recipe
        study.enqueue_trial({"optimizer": "SGD", "lr0": 0.01, "freeze": 0, "mosaic": 1.0, "scale": 0.5, "hsv_v": 0.4})

    def objective(trial):
        out = train(space(trial) | {"fraction": SEARCH_FRACTION}, epochs, f"trial-{trial.number:02d}", trial)
        for k in ("mAP50", "précision", "rappel", "epoch"):
            trial.set_user_attr(k, out[k])
        trial.set_user_attr("curve", out["curve"])
        return out["mAP50-95"]

    done = sum(t.state.name in ("COMPLETE", "PRUNED") for t in study.trials)
    study.optimize(objective, n_trials=max(0, n_trials - done), catch=(RuntimeError,))
    return study


def best_params() -> dict:
    import optuna

    return optuna.load_study(study_name=STUDY_NAME, storage=STUDY).best_params


def main(argv: list[str]) -> int:
    if argv and argv[0] == "search":
        n = int(argv[1]) if len(argv) > 1 else 10
        epochs = int(argv[2]) if len(argv) > 2 else 6
        st = search(n, epochs)
        print(st.best_value, json.dumps(st.best_params))
        return 0
    if argv and argv[0] == "final":
        epochs = int(argv[1]) if len(argv) > 1 else 30
        out = train(best_params(), epochs, "final")
        (RUNS / "final.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        print(json.dumps({k: v for k, v in out.items() if k != "curve"}))
        return 0
    if argv == ["base"]:
        out = baseline_val()
        RUNS.mkdir(parents=True, exist_ok=True)
        (RUNS / "base_val.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        print(out)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
