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
    python -m flowview.finetune engines [epochs]             # same recipe, 3 classes (flowview.engine_set)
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
HEAD = "coco80"                                     # or "person": see data_yaml()
STUDY_NAME = "finetune-yolo26s-coco80-nowarmup"
SEARCH_FRACTION = 0.3                               # share of the training tiles seen by each Optuna trial (time)
FIXED = {"imgsz": IMGSZ, "batch": BATCH, "workers": WORKERS, "device": 0, "plots": False, "verbose": True,
         "seed": 0, "deterministic": False, "amp": True, "cache": False, "exist_ok": True, "patience": 100,
         "fliplr": 0.5, "flipud": 0.0, "degrees": 0.0, "translate": 0.1}


def data_yaml() -> str:
    """The dataset declared with COCO's 80 class names, our 'personne' being COCO's class 0 'person'.

    Ultralytics 8.4 copies the classification layer of the head class by class, matching the class *names*. Our
    1-class data.yaml says 'personne', which matches nothing in COCO, so that layer started from zero and the model
    had to learn again what a person is: mAP50-95 0.43 after 2 epochs, against 0.68 for the untouched COCO weights.
    Declaring COCO's 80 names keeps the whole layer (a 1-class 'person' would too: 0.62 against 0.64 after one
    epoch, measured); the 79 other classes simply never appear in our labels. The service keeps 'classes: [0]'.
    New classes on Monday: their COCO name and index when COCO has them (e.g. dog), else appended after 79."""
    from ultralytics.utils import ROOT, YAML

    coco = YAML.load(ROOT / "cfg/datasets/coco.yaml")["names"]
    names = coco if HEAD == "coco80" else {0: "person"}
    base = (ts.DATASET / "data.yaml").read_text(encoding="utf-8").split("names:")[0]
    out = ts.DATASET / f"data_{HEAD}.yaml"
    out.write_text(base + "names:\n" + "".join(f"  {i}: {n}\n" for i, n in names.items()), encoding="utf-8")
    return str(out)


def space(trial) -> dict:
    """The searched hyperparameters, each explained in notebook 05."""
    return {"optimizer": trial.suggest_categorical("optimizer", ["SGD", "AdamW"]),
            "lr0": trial.suggest_float("lr0", 3e-5, 1e-2, log=True),
            "freeze": trial.suggest_categorical("freeze", [0, 10]),
            "mosaic": trial.suggest_float("mosaic", 0.0, 1.0),
            "scale": trial.suggest_float("scale", 0.0, 0.6),
            "hsv_v": trial.suggest_float("hsv_v", 0.0, 0.5)}


def train(params: dict, epochs: int, name: str, trial=None, base: str = BASE, data: str | None = None) -> dict:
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
    args = FIXED | params | {"data": data or data_yaml(), "epochs": epochs, "project": str(RUNS.resolve()),
                             "name": name, "close_mosaic": max(1, epochs // 5), "warmup_epochs": 0}
    # No warmup: Ultralytics' warmup starts the biases at a learning rate of 0.1 whatever lr0 is. Measured with
    # trial 3's settings, one epoch: mAP50-95 0.56 with warmup, 0.64 without (COCO weights: 0.68).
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


def baseline_val(weights: str = BASE, name: str = "base-val") -> dict:
    """Weights measured on the validation tiles; by default the COCO weights, not trained on our tiles (the 'before'
    of the search). The same call measures a trained model, so that both numbers come from the same calculation."""
    from ultralytics import YOLO

    m = YOLO(weights).val(data=data_yaml(), imgsz=IMGSZ, batch=BATCH, device=0, plots=False,
                       verbose=False, classes=[0], project=str(RUNS.resolve()), name=name, exist_ok=True)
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
        out = train(space(trial) | {"fraction": SEARCH_FRACTION}, epochs, f"nowarmup-trial-{trial.number:02d}", trial)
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
    if argv and argv[0] == "engines":
        from flowview.engine_set import DATASET

        out = train(best_params(), int(argv[1]) if len(argv) > 1 else 15, "engines", data=str(DATASET / "data.yaml"))
        (RUNS / "engines.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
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
