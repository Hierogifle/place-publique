"""Judge settings of use on the test half: a setting (structure, thresholds, merge IoU) -> counting and detection.

Used by notebook 05 for the current service setting and the setting Optuna found, and by the fine-tuned model.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from flowview import compare, study
from flowview import detect_raw as dr
from flowview import evaluate as ev
from flowview import tune_usage as tu
from flowview.rect_study import detection


def images_table(gt: dict, pred: dict[str, int], files: list[str]) -> pd.DataFrame:
    rows = [{"file": f, "camera": f[:3], "moment": gt[f]["moment"], "affluence": gt[f]["crowd_level"],
             "jour": gt[f]["moment"] in ev.OPERATING, "vrai": gt[f]["true"], "compté": pred[f]} for f in files]
    df = pd.DataFrame(rows)
    df["écart"] = df["compté"] - df["vrai"]
    df["erreur rel."] = (df["écart"].abs() / df["vrai"]).where(df["vrai"] >= 5)
    df["biais rel."] = (df["écart"] / df["vrai"]).where(df["vrai"] >= 5)
    return df


def judge(s: dict, raw: dict, setting: dict, files: list[str]) -> dict:
    """Counting (S1 to S5 with intervals) and box detection of one setting on files (the test half)."""
    gt = s["gt"]
    prep = tu.Prepared(raw, gt, files)
    pred = tu.counts(prep, gt, setting["conf"], setting["conf_off"], setting["nms_iou"])
    img = images_table(gt, pred, files)
    ci = compare.thresholds_with_ci(img)
    day = [f for f in files if gt[f]["moment"] in ev.OPERATING]
    rule = lambda f: setting["conf"][f[:3]] if gt[f]["moment"] in ev.OPERATING else setting["conf_off"]
    dets = tu.merged_boxes(prep, gt, setting["conf"], setting["conf_off"], setting["nms_iou"], floor=ev.CACHE_CONF)
    det = detection(s, dets, day, rule)
    return {"conf": {ev.CAMERA[c]: v for c, v in setting["conf"].items()}, "conf_off": setting["conf_off"],
            "images": img, "ci": ci, "det": det, "setting": setting,
            "objective": tu.objective_value([ci[n][0] for n in compare.S_NAMES])}


def paired(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """a against b image by image: relative error on day images with >= 5 people (S1 images), absolute error on
    the others (S2 images). Wilcoxon signed-rank test and bootstrap interval of the median difference."""
    from flowview import stats

    out = {}
    for label, col, query in (("≥ 5 personnes, erreur relative", "erreur rel.", "jour and vrai >= 5"),
                              ("< 5 personnes, erreur absolue", "abs", "jour and vrai < 5")):
        x, y = a.query(query).set_index("file"), b.query(query).set_index("file")
        ex = x["écart"].abs() if col == "abs" else x[col]
        ey = y["écart"].abs() if col == "abs" else y[col]
        both = pd.concat([ex, ey], axis=1, keys=["a", "b"]).dropna()
        w = stats.wilcoxon(both["a"].to_numpy(), both["b"].to_numpy())
        d = stats.bootstrap_ci((both["a"] - both["b"]).to_numpy(), np.mean if col == "abs" else np.median)
        out[label] = {"images": len(both), "écart (a − b)": d[0], "IC bas": d[1], "IC haut": d[2],
                      "a meilleur": int((both["a"] < both["b"]).sum()), "b meilleur": int((both["a"] > both["b"]).sum()),
                      "p (Wilcoxon)": w["p"]}
    return out


def service_raw(files: list[str]) -> dict:
    return dr.load(tu.structure_key(640, 0.25, False))


__all__ = ["images_table", "judge", "paired", "study"]
