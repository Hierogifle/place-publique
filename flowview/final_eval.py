"""Step 3c of notebook 05: the one judgement on the test half, its comparisons fixed before any test result was seen.

Four candidates, all YOLO26s, all measured by usage_eval.judge on the 109 test images:
- service            COCO weights, settings of use of configs/detector.json;
- réglé              COCO weights, the settings Optuna found on the 131 tuning images (structure free);
- réglé-val          COCO weights, service structure, thresholds found by Optuna on the 33 validation images;
- affiné             our fine-tuned weights (the 3-class model, judged here on persons alone), service structure,
                     thresholds found the same way on the same 33 images.
'affiné' against 'réglé-val' isolates the training: same structure, same images for the thresholds, same search.

The thresholds of the fine-tuned model never come from its 98 training images: it has learnt them by heart.

    python -m flowview.final_eval detect    # GPU: the runs still missing (validation and test images)
    python -m flowview.final_eval judge     # CPU: thresholds, test half, official and completed ground truth
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

from flowview import compare, usage_eval
from flowview import detect_raw as dr
from flowview import evaluate as ev
from flowview import rect_study as rs
from flowview import train_set as ts
from flowview import tune_usage as tu

TUNED = "models/yolo26s-flowview.pt"                # copy of the final training's best.pt (out of Git)
STRUCT = (640, 0.25, False)                         # the service structure, and the scale of the training tiles
OUT = Path("data/reference/baseline/final_eval.pkl")
PAIRS = [("réglé", "service"), ("affiné", "service"), ("affiné", "réglé-val")]


def val_files() -> list[str]:
    return sorted(json.loads(ts.SPLIT.read_text(encoding="utf-8"))["val"])


def best_usage() -> dict:
    """The best setting of all the searches on the tuning half: the free one and the one per structure."""
    import optuna

    names = [n for n in optuna.get_all_study_names(tu.STUDY) if n == "usage-yolo26s" or n.startswith("usage-structure-")]
    best = min((optuna.load_study(study_name=n, storage=tu.STUDY) for n in names), key=lambda st: st.best_value)
    return tu.setting_of(best.best_params)


def detect() -> None:
    _, tune, test = tu.halves()
    u = best_usage()
    for st in {STRUCT, (u["tile"], u["overlap"], u["tta"])}:
        dr.run(tu.WEIGHTS, st[0], 2 * st[0], st[1], st[2], ev.CACHE_CONF, sorted(tune + test), quiet=True)
    dr.run(TUNED, STRUCT[0], 2 * STRUCT[0], STRUCT[1], STRUCT[2], ev.CACHE_CONF, sorted(val_files() + test), quiet=True)


def candidates(trials: int = 400) -> dict[str, tuple[str, dict]]:
    kw = {"files": val_files(), "structures": [STRUCT]}
    coco = tu.search(trials, study_name="usage-val-coco", weights=tu.WEIGHTS, **kw)
    tuned = tu.search(trials, study_name="usage-val-affine", weights=TUNED, **kw)
    return {"service": (tu.WEIGHTS, tu.SERVICE), "réglé": (tu.WEIGHTS, best_usage()),
            "réglé-val": (tu.WEIGHTS, tu.setting_of(coco.best_params)),
            "affiné": (TUNED, tu.setting_of(tuned.best_params))}


def judge() -> dict:
    s = rs.setup()
    truths = {"officielle": s, "complétée": rs.augmented(s)}
    out = {"candidats": candidates(), "résultats": {}, "paires": {}}
    for truth, st in truths.items():
        res = {}
        for name, (w, setting) in out["candidats"].items():
            raw = dr.load(tu.structure_key(setting["tile"], setting["overlap"], setting["tta"], w))
            res[name] = usage_eval.judge(st, raw, setting, s["test"])
        out["résultats"][truth] = res
        out["paires"][truth] = {f"{a} − {b}": usage_eval.paired(res[a]["images"], res[b]["images"]) for a, b in PAIRS}
    OUT.write_bytes(pickle.dumps(out))
    return out


def table(res: dict):
    """S1 to S5, MAE, bias and detection metrics of each candidate."""
    import pandas as pd

    rows = {}
    for name, r in res.items():
        day = r["images"].query("jour")
        ci = {k: r["ci"][n] for n, k in zip(compare.S_NAMES, ("S1", "S2", "S3", "S4", "S5"))}
        rows[name] = {k: v[0] for k, v in ci.items()} | {
            "seuils tenus": sum(ev.passes(n, r["ci"][n][0]) for n in compare.S_NAMES),
            "MAE (jour)": day["écart"].abs().mean(), "biais (jour)": day["écart"].mean(),
            **{k: r["det"][k] for k in ("précision", "rappel", "F1", "IoU moyen", "mAP50", "mAP50-95")},
            "mAP50 IC": r["det"]["mAP50 IC"], "F1 IC": r["det"]["F1 IC"]}
    return pd.DataFrame(rows).T


def main(argv: list[str]) -> int:
    if argv == ["detect"]:
        detect()
        return 0
    if argv == ["judge"]:
        import pandas as pd

        pd.set_option("display.width", 250, "display.max_columns", 40, "display.precision", 3)
        out = judge()
        print(json.dumps({k: v for k, v in out["candidats"].items()}, ensure_ascii=False, indent=1))
        for truth, res in out["résultats"].items():
            print("\nvérité", truth)
            print(table(res).to_string())
            for pair, r in out["paires"][truth].items():
                print(pair)
                print(pd.DataFrame(r).T.to_string())
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
