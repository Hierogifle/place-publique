"""Step 3a of notebook 05: Optuna on the settings of use of the service detector, without any training.

Settings searched (the model, YOLO26s, does not change):
- confidence threshold per camera (day) and outside operating hours: below it a box is dropped;
- IoU of the merge of duplicates between tiles (fixed at 0.5 so far, never measured): two boxes overlapping more
  than this are taken as the same person seen by two tiles;
- tile size (enlarged twice for the model) and overlap between tiles (0.25 so far, never measured);
- test-time augmentation (TTA): the model also sees flipped and rescaled copies of each tile and the answers are
  merged; slower, sometimes more robust.

Protocol: the search sees only the tuning half (ADR 0041); the test half judges once, at the end, the best setting
and the current service setting side by side.

Objective (lower is better): each of S1 to S5 divided by its threshold (ADR 0026), i.e. the share of the allowed
error it uses; their mean, plus every excess above 1 (a failed threshold costs much more than a thin margin).
Counting is what the client needs; detection metrics are reported next to it, not optimised.

    python -m flowview.tune_usage grid [tune|test|all]   # model runs of the structure grid (GPU, cached)
    python -m flowview.tune_usage search [n_trials]      # Optuna on the cached runs (CPU)
    python -m flowview.tune_usage structures             # 60 trials for each structure, to rank them fairly (CPU)
"""
from __future__ import annotations

import json
import sys

import numpy as np

from flowview import detect_raw as dr
from flowview import evaluate as ev
from flowview.zones import annotated_camera, load_zones, without_removed, zone_of

WEIGHTS = "models/yolo26s.pt"
# (tile, overlap, tta): tile in pixels of the panorama, enlarged twice for the model (imgsz = 2 x tile)
STRUCTURES = [(t, o, False) for t in (480, 640, 800) for o in (0.15, 0.25, 0.35)] + [(640, 0.25, True)]
SERVICE = {"tile": 640, "overlap": 0.25, "tta": False, "nms_iou": 0.5,
           "conf": {"ARC": 0.20, "GRZ": 0.15, "MTB": 0.15}, "conf_off": 0.25}       # ADR 0045
STUDY = "sqlite:///data/reference/baseline/optuna.db"           # out of Git (data/reference/baseline/)
LIMITS = [0.20, 1.5, 0.10, 0.25, 0.5]


def structure_key(tile: int, overlap: float, tta: bool, weights: str = WEIGHTS) -> str:
    return dr.key(weights, tile, 2 * tile, overlap, tta)


def halves() -> tuple[dict, list[str], list[str]]:
    gt = ev.load_gt()
    tune, test = ev.split(gt)
    return gt, tune, test


def run_grid(files: list[str], structures=STRUCTURES) -> None:
    model = ev.load_model(WEIGHTS)
    for tile, overlap, tta in structures:
        print("structure", tile, overlap, tta, flush=True)
        dr.run(WEIGHTS, tile, 2 * tile, overlap, tta, ev.CACHE_CONF, files, model=model, quiet=True)


class Prepared:
    """Raw boxes of one structure as arrays, with the counted zone of each box's feet computed once."""

    def __init__(self, raw: dict, gt: dict, files: list[str]):
        cams = load_zones(ev.ZONES)
        with open("data/reference/manifest.csv", encoding="utf-8") as fh:
            import csv
            meta = {r["file"]: r for r in csv.DictReader(fh)}
        self.items = {}
        for f in files:
            cam = without_removed(cams[ev.CAMERA[f[:3]]])
            if gt[f]["session"] == "B":
                cam = annotated_camera(cam)
            size = (int(meta[f]["width"]), int(meta[f]["height"]))
            b = np.array(raw["images"][f], float).reshape(-1, 5)
            inz = np.array([zone_of(((x0 + x1) / 2, y1), cam, size) is not None for x0, _, x1, y1, _ in b], bool)
            order = np.argsort(-b[:, 4], kind="stable")
            self.items[f] = (b[order, :4], b[order, 4], inz[order])


def nms_keep(boxes: np.ndarray, iou: float) -> np.ndarray:
    """Greedy NMS on boxes already sorted by decreasing score (same rule as flowview.preannotate.nms)."""
    n = len(boxes)
    alive = np.ones(n, bool)
    if n == 0:
        return alive
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    for k in range(n):
        if not alive[k]:
            continue
        rest = np.nonzero(alive[k + 1:])[0] + k + 1
        if not len(rest):
            break
        b = boxes[rest]
        ix = np.clip(np.minimum(b[:, 2], boxes[k, 2]) - np.maximum(b[:, 0], boxes[k, 0]), 0, None)
        iy = np.clip(np.minimum(b[:, 3], boxes[k, 3]) - np.maximum(b[:, 1], boxes[k, 1]), 0, None)
        inter = ix * iy
        union = area[rest] + area[k] - inter
        alive[rest[inter / np.where(union > 0, union, 1) >= iou]] = False
    return alive


def counts(prep: Prepared, gt: dict, conf: dict[str, float], conf_off: float, nms_iou: float) -> dict[str, int]:
    out = {}
    for f, (b, s, inz) in prep.items.items():
        c = conf[f[:3]] if gt[f]["moment"] in ev.OPERATING else conf_off
        k = s >= c
        keep = nms_keep(b[k], nms_iou)
        out[f] = int(inz[k][keep].sum())
    return out


def merged_boxes(prep: Prepared, gt: dict, conf: dict[str, float], conf_off: float, nms_iou: float,
                 floor: float | None = None) -> dict[str, list]:
    """Boxes after the merge, for detection metrics: kept from score floor (default: the operating threshold)."""
    out = {}
    for f, (b, s, _) in prep.items.items():
        c = floor if floor is not None else (conf[f[:3]] if gt[f]["moment"] in ev.OPERATING else conf_off)
        k = s >= c
        keep = nms_keep(b[k], nms_iou)
        out[f] = np.hstack([b[k][keep], s[k][keep, None]]).tolist()
    return out


def s_scores(gt: dict, pred: dict[str, int]) -> list[float]:
    sc = ev.scores(gt, {f: {"pred": n, "zones": {}} for f, n in pred.items()})
    return [sc[n] for n in ev.THRESHOLDS]


def objective_value(s: list[float]) -> float:
    t = [abs(v) / lim for v, lim in zip(s, LIMITS)]
    t = [0.0 if np.isnan(v) else v for v in t]
    return float(np.mean(t) + sum(max(0.0, v - 1) for v in t))


def search(n_trials: int = 400, seed: int = 20261218, study_name: str = "usage-yolo26s", weights: str = WEIGHTS,
           files: list[str] | None = None, structures=STRUCTURES, start: dict | None = None):
    """TPE search of the settings of use on files (default: the whole tuning half). The fine-tuned model reuses it
    with its own weights, one structure, and the validation images only (its training images would flatter it)."""
    import optuna

    gt, tune, _ = halves()
    tune = files or tune
    preps = {}
    avail = [st for st in structures if (dr.RAW / f"{structure_key(*st, weights)}.json").exists()
             and all(f in dr.load(structure_key(*st, weights))["images"] for f in tune)]
    labels = {f"{t}/{o}/{'tta' if a else 'no'}": (t, o, a) for t, o, a in avail}

    def objective(trial):
        st = labels[trial.suggest_categorical("structure", sorted(labels))]
        if st not in preps:
            preps[st] = Prepared(dr.load(structure_key(*st, weights)), gt, tune)
        conf = {c: trial.suggest_float(f"conf_{c}", 0.05, 0.6) for c in ("ARC", "GRZ", "MTB")}
        off = trial.suggest_float("conf_off", 0.05, 0.7)
        iou = trial.suggest_float("nms_iou", 0.3, 0.8)
        s = s_scores(gt, counts(preps[st], gt, conf, off, iou))
        for name, v in zip(("S1", "S2", "S3", "S4", "S5"), s):
            trial.set_user_attr(name, v)
        return objective_value(s)

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(study_name=study_name, storage=STUDY, load_if_exists=True, direction="minimize",
                                sampler=optuna.samplers.TPESampler(seed=seed))
    # the current service setting is the first trial, so the search starts from what exists
    if not study.trials:
        study.enqueue_trial(start or {"structure": "640/0.25/no", "conf_ARC": 0.20, "conf_GRZ": 0.15,
                                      "conf_MTB": 0.15, "conf_off": 0.25, "nms_iou": 0.5})
    study.optimize(objective, n_trials=max(0, n_trials - len(study.trials)))
    return study


def compare_structures(n_trials: int = 60) -> dict[str, float]:
    """The same number of trials for each structure. The free search (TPE) spent 371 of its 400 trials on one
    structure and 2 to 8 on the others: enough to find a good setting, not to rank the structures."""
    out = {}
    for t, o, a in STRUCTURES:
        label = f"{t}/{o}/{'tta' if a else 'no'}"
        start = {"structure": label, "conf_ARC": 0.20, "conf_GRZ": 0.15, "conf_MTB": 0.15, "conf_off": 0.25, "nms_iou": 0.5}
        out[label] = search(n_trials, study_name=f"usage-structure-{label}", structures=[(t, o, a)], start=start).best_value
        print(label, round(out[label], 3), flush=True)
    return out


def setting_of(params: dict) -> dict:
    t, o, a = params["structure"].split("/")
    return {"tile": int(t), "overlap": float(o), "tta": a == "tta", "nms_iou": params["nms_iou"],
            "conf": {c: params[f"conf_{c}"] for c in ("ARC", "GRZ", "MTB")}, "conf_off": params["conf_off"]}


def main(argv: list[str]) -> int:
    if argv and argv[0] == "grid":
        gt, tune, test = halves()
        which = argv[1] if len(argv) > 1 else "tune"
        files = {"tune": tune, "test": test, "all": sorted(gt)}[which]
        run_grid(files)
        return 0
    if argv and argv[0] == "search":
        st = search(int(argv[1]) if len(argv) > 1 else 400)
        print(st.best_value, json.dumps(st.best_params, indent=1))
        return 0
    if argv == ["structures"]:
        compare_structures()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
