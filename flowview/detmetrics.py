"""Step 2 of notebook 04: detection metrics on boxes, next to the counting thresholds S1 to S5.

Counting (S1 to S5, ADR 0026) says whether the number is right, which is what the client buys. Detection metrics say
whether the model finds each person at the right place, which is what training improves and what explains a counting
error (a right total can hide misses and false detections that cancel out).

Matching rule (COCO): detections are taken by decreasing score; each one takes the not yet matched true box it overlaps
most, if their IoU (intersection over union: shared area / combined area) reaches the threshold.
- True boxes **outside the counted zones** (feet outside, or in a removed zone) are *ignored*, not missed: nobody
  annotated beyond the zone borders (ADR 0039). So are the 140 estimated boxes (a real person, a guessed outline).
  A detection matched to an ignored box is ignored too.
- A detection left unmatched is a false detection only if its feet fall in a counted zone; elsewhere nobody checked.

Measures: precision (share of detections that are real people), recall (share of real people found), F1 (their
harmonic mean), at the operating threshold of each camera; AP50 (area under the precision-recall curve, IoU >= 0.5),
AP50-95 (AP averaged over IoU 0.50, 0.55 ... 0.95, which also rewards tight boxes), and the mean IoU of the matched
pairs. With one class, mAP = AP.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from flowview import evaluate as ev
from flowview.stats import IOU_THRESHOLDS, ap_from_flags, iou_matrix
from flowview.zones import annotated_camera, load_zones, without_removed, zone_of

HEIGHT_BINS = [(0, 10), (10, 20), (20, 40), (40, 80), (80, 100_000)]


def bin_of(h: float) -> str:
    for lo, hi in HEIGHT_BINS:
        if lo <= h < hi:
            return f"{lo}–{hi} px" if hi < 100_000 else f"≥ {lo} px"
    return "?"


def counted_camera(f: str, session: str, cams: dict) -> dict:
    cam = without_removed(cams[ev.CAMERA[f[:3]]])
    return annotated_camera(cam) if session == "B" else cam


def image_inputs(boxes: dict, dets: dict[str, list], files: list[str]) -> list[dict]:
    """Per image: true boxes (with an ignore flag), detections (score, and whether their feet are in a counted zone)."""
    cams = load_zones(ev.ZONES)
    out = []
    for f in files:
        im = boxes["images"][f]
        cam = counted_camera(f, im["session"], cams)
        size = (im["width"], im["height"])
        people = [it for it in im["boxes"] if it["label"] == "personne"]
        counted_ids = {z["id"] for z in cam["zones"]}
        t = np.array([it["box"] for it in people], float).reshape(-1, 4)
        # estimated boxes (a point no detection contained) mark a real person but a guessed outline: ignored here
        ign = np.array([it["zone"] not in counted_ids or it["box_source"] == "estimated" for it in people], bool)
        d = np.array([b[:4] for b in dets.get(f, [])], float).reshape(-1, 4)
        sc = np.array([b[4] for b in dets.get(f, [])], float)
        inz = np.array([zone_of(((b[0] + b[2]) / 2, min(b[3], size[1] - 1)), cam, size) is not None for b in d], bool)
        out.append({"file": f, "truth": t, "ignore": ign, "dets": d, "scores": sc, "in_zone": inz,
                    "heights": t[:, 3] - t[:, 1], "det_heights": d[:, 3] - d[:, 1]})
    return out


def match(x: dict, thr: float, conf: float = 0.0) -> dict:
    """COCO matching of one image at one IoU threshold, keeping detections scored at least conf.

    Returns per detection: kept (scored >= conf and not ignored), true positive flag, IoU with its match;
    per true box: found flag."""
    keep = x["scores"] >= conf
    order = np.argsort(-x["scores"], kind="stable")
    n_t, n_d = len(x["truth"]), len(x["dets"])
    tp, ignored, iou_of = np.zeros(n_d, bool), ~x["in_zone"].copy(), np.zeros(n_d)
    found = np.zeros(n_t, bool)
    if n_t and n_d:
        iou = iou_matrix(x["truth"], x["dets"])
        taken = np.zeros(n_t, bool)
        for j in order:
            if not keep[j]:
                continue
            # real (non-ignored) boxes first, as COCO does, then ignored ones
            col = np.where(taken | x["ignore"], -1.0, iou[:, j])
            i = int(col.argmax())
            if col[i] < thr:
                col = np.where(taken | ~x["ignore"], -1.0, iou[:, j])
                i = int(col.argmax())
                if col[i] < thr:
                    continue
            taken[i] = True
            if x["ignore"][i]:
                ignored[j] = True
            else:
                tp[j], found[i], ignored[j], iou_of[j] = True, True, False, iou[i, j]
    kept = keep & ~ignored
    return {"kept": kept, "tp": tp & kept, "iou": iou_of, "found": found}


def detection_metrics(inputs: list[dict], conf_of) -> dict:
    """Precision, recall, F1 and mean IoU at the operating thresholds conf_of(file) and IoU 0.5; AP50, AP50-95."""
    tp = n_det = n_true = 0
    ious = []
    for x in inputs:
        m = match(x, 0.5, conf_of(x["file"]))
        tp += int(m["tp"].sum())
        n_det += int(m["kept"].sum())
        n_true += int((~x["ignore"]).sum())
        ious += m["iou"][m["tp"]].tolist()
    p = tp / n_det if n_det else float("nan")
    r = tp / n_true if n_true else float("nan")
    ap = average_precision(inputs)
    return {"précision": p, "rappel": r, "F1": 2 * p * r / (p + r) if p + r else float("nan"),
            "IoU moyen": float(np.mean(ious)) if ious else float("nan"), "mAP50": ap[0.5],
            "mAP50-95": float(np.mean(list(ap.values()))), "vrais": n_true, "détections": n_det, "appariés": tp}


def flags(inputs: list[dict], thr: float) -> list[tuple[np.ndarray, np.ndarray]]:
    out = []
    for x in inputs:
        m = match(x, thr)
        out.append((x["scores"][m["kept"]], m["tp"][m["kept"]]))
    return out


def average_precision(inputs: list[dict], thresholds=IOU_THRESHOLDS) -> dict[float, float]:
    n_true = int(sum((~x["ignore"]).sum() for x in inputs))
    return {t: ap_from_flags(flags(inputs, t), n_true) for t in thresholds}


def bootstrap(inputs: list[dict], conf_of, n: int = 1000, seed: int = 20261218) -> dict[str, tuple[float, float]]:
    """95 % intervals of F1 and AP50 by resampling images (the image is the unit, as for S1 to S5)."""
    f50 = flags(inputs, 0.5)
    per = []
    for x in inputs:
        m = match(x, 0.5, conf_of(x["file"]))
        per.append((int(m["tp"].sum()), int(m["kept"].sum()), int((~x["ignore"]).sum())))
    per = np.array(per)
    rng = np.random.default_rng(seed)
    f1s, aps = [], []
    for _ in range(n):
        k = rng.integers(0, len(inputs), len(inputs))
        tp, nd, nt = per[k].sum(0)
        p, r = (tp / nd if nd else 0), (tp / nt if nt else 0)
        f1s.append(2 * p * r / (p + r) if p + r else 0)
        aps.append(ap_from_flags([f50[i] for i in k], int(nt)))
    q = lambda v: tuple(float(x) for x in np.nanquantile(v, [0.025, 0.975]))
    return {"F1": q(f1s), "mAP50": q(aps)}


def by_height(inputs: list[dict], conf_of) -> list[dict]:
    """Recall by true height and precision by detected height, at the operating thresholds and IoU 0.5."""
    found, total, tpd, nd = (defaultdict(int) for _ in range(4))
    for x in inputs:
        m = match(x, 0.5, conf_of(x["file"]))
        for h, ok, ign in zip(x["heights"], m["found"], x["ignore"]):
            if not ign:
                total[bin_of(h)] += 1
                found[bin_of(h)] += bool(ok)
        for h, k, t in zip(x["det_heights"], m["kept"], m["tp"]):
            if k:
                nd[bin_of(h)] += 1
                tpd[bin_of(h)] += bool(t)
    rows = []
    for lo, hi in HEIGHT_BINS:
        b = bin_of(lo)
        rows.append({"hauteur": b, "personnes": total[b], "rappel": found[b] / total[b] if total[b] else np.nan,
                     "détections": nd[b], "précision": tpd[b] / nd[b] if nd[b] else np.nan})
    return rows


def recall_at_iou(inputs: list[dict], conf_of, thresholds=(0.1, 0.3, 0.5, 0.7)) -> dict[float, float]:
    """Recall at several IoU thresholds: tiny people lose IoU for a shift of one or two pixels."""
    out = {}
    for t in thresholds:
        f = n = 0
        for x in inputs:
            m = match(x, t, conf_of(x["file"]))
            f += int(m["found"].sum())
            n += int((~x["ignore"]).sum())
        out[t] = f / n
    return out
