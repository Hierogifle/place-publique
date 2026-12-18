"""Data of notebooks 02 and 03: counts and detections laid out per image, per zone and per person, and the measured
status of each zone (ADR 0042 rule).

Notebook 02 studies YOLO26n with the step 1.8 settings (zones v3.1 without the removed zone G3, ADR 0042): the
service until ADR 0045, which moved it to YOLO26s. Its thresholds are pinned here, not read from configs/detector.json,
so that the notebook keeps measuring the same thing. Same test half as ADR 0041 unless said otherwise.
No webcam image is ever returned: only numbers and coordinates.

    python -m flowview.study status            # zone status with the service settings of configs/detector.json
    python -m flowview.study status --write    # same, written into configs/zones_lesarcs.json
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from flowview import evaluate as ev
from flowview import quality as q
from flowview import stats
from flowview.zones import annotated_camera, load_zones, without_removed, zone_of

# YOLO26n with the step 1.8 settings (ADR 0041 and 0042): the service until ADR 0045, studied in notebooks 02 and 03
STUDIED = "yolo26n-tiles640x2"
STUDIED_CONF = {"arcabulle": 0.15, "grizzly": 0.25, "mont-blanc": 0.20}
STUDIED_OFF = 0.35
MANIFEST = Path("data/reference/manifest.csv")


def setup() -> dict:
    """Everything the notebook needs, loaded once."""
    gt = ev.load_gt()
    conf = {s: STUDIED_CONF[ev.CAMERA[s]] for s in ev.CAMERA}
    dets = {name: json.loads((ev.CACHE / f"{name}.json").read_text(encoding="utf-8"))
            for name in ev.CONFIGS if (ev.CACHE / f"{name}.json").exists()}
    tune, test = ev.split(gt)
    with MANIFEST.open(encoding="utf-8") as fh:
        meta = {r["file"]: r for r in csv.DictReader(fh)}
    return {"gt": gt, "conf": conf, "conf_off": STUDIED_OFF, "dets": dets,
            "rule": ev.conf_rule(conf, STUDIED_OFF, gt), "tune": tune, "test": test, "meta": meta,
            "truth": q.truth_points(), "cams": load_zones(ev.ZONES)}


def images(s: dict, files: list[str], config: str = STUDIED, conf_of=None) -> pd.DataFrame:
    """One row per image: true and counted people in the counted zones, with the image's conditions."""
    gt, conf_of = s["gt"], conf_of or s["rule"]
    pred = ev.counted(s["dets"][config], gt, files, conf_of)
    rows = []
    for f in files:
        g, m = gt[f], s["meta"][f]
        rows.append({"file": f, "camera": f[:3], "moment": g["moment"], "affluence": g["crowd_level"],
                     "météo": m.get("weather") or "inconnue", "session": g["session"],
                     "jour": g["moment"] in ev.OPERATING, "vrai": g["true"], "compté": pred[f]["pred"]})
    df = pd.DataFrame(rows)
    df["écart"] = df["compté"] - df["vrai"]
    df["erreur rel."] = (df["écart"].abs() / df["vrai"]).where(df["vrai"] >= 5)
    df["biais rel."] = (df["écart"] / df["vrai"]).where(df["vrai"] >= 5)
    return df


def zones(s: dict, files: list[str], config: str = STUDIED) -> pd.DataFrame:
    """One row per image and counted zone: true and counted people."""
    gt = s["gt"]
    pred = ev.counted(s["dets"][config], gt, files, s["rule"])
    rows = []
    for f in files:
        cam = without_removed(s["cams"][ev.CAMERA[f[:3]]])
        for z in dict.fromkeys(z["id"] for z in cam["zones"]):
            rows.append({"file": f, "camera": f[:3], "zone": z, "jour": gt[f]["moment"] in ev.OPERATING,
                         "vrai": gt[f]["zones"].get(z, 0), "compté": pred[f]["zones"].get(z, 0)})
    return pd.DataFrame(rows)


def size(s: dict, f: str) -> tuple[int, int]:
    m = s["meta"][f]
    return int(m["width"]), int(m["height"])


def points(s: dict, files: list[str], conf_of=None, config: str = STUDIED, keep_removed: bool = False) -> dict:
    """Session B, person by person: true people and detections in the annotated counted zones, matched one to one.

    Returns, per image, the people (zone, height, foot), the detections (zone, height, foot, confidence) and the
    pairs (person, detection, distance) from stats.match_optimal. keep_removed keeps G3 (for the zone matrix)."""
    conf_of = conf_of or s["rule"]
    out = {}
    for f in files:
        if f not in s["truth"]:
            continue
        cam = s["cams"][ev.CAMERA[f[:3]]]
        cam = annotated_camera(cam if keep_removed else without_removed(cam))
        sz = size(s, f)
        people = []
        for p in s["truth"][f]:
            if p["label"] != "personne":
                continue
            z = zone_of((p["foot_x"], p["foot_y"]), cam, sz)
            if z:
                people.append(p | {"z": z, "h": p["box"][3] - p["box"][1]})
        dets = []
        for b in s["dets"][config]["images"][f]:
            if b[4] < conf_of(f):
                continue
            z = zone_of(((b[0] + b[2]) / 2, b[3]), cam, sz)
            if z:
                dets.append({"box": b[:4], "conf": b[4], "z": z, "h": b[3] - b[1],
                             "foot_x": (b[0] + b[2]) / 2, "foot_y": b[3]})
        pairs = stats.match_optimal(people, [d["box"] for d in dets])
        out[f] = {"people": people, "dets": dets, "pairs": pairs, "size": sz}
    return out


def prf_by(pts: dict, key) -> pd.DataFrame:
    """Precision, recall and F1 grouped by key(image, item): a person counts for recall, a detection for precision."""
    tp_p, n_p, tp_d, n_d = (defaultdict(int) for _ in range(4))
    for f, r in pts.items():
        found = {i for i, _, _ in r["pairs"]}
        used = {j for _, j, _ in r["pairs"]}
        for i, p in enumerate(r["people"]):
            k = key(f, p)
            n_p[k] += 1
            tp_p[k] += i in found
        for j, d in enumerate(r["dets"]):
            k = key(f, d)
            n_d[k] += 1
            tp_d[k] += j in used
    rows = []
    for k in sorted(set(n_p) | set(n_d), key=str):
        rec = tp_p[k] / n_p[k] if n_p[k] else float("nan")
        pre = tp_d[k] / n_d[k] if n_d[k] else float("nan")
        f1 = 2 * pre * rec / (pre + rec) if n_p[k] and n_d[k] and pre + rec else float("nan")
        rows.append({"groupe": k, "précision": pre, "rappel": rec, "F1": f1, "personnes": n_p[k], "détections": n_d[k]})
    return pd.DataFrame(rows).set_index("groupe")


HEIGHT_BINS = [(0, 10), (10, 20), (20, 40), (40, 80), (80, 10_000)]


def height_bin(h: float) -> str:
    for lo, hi in HEIGHT_BINS:
        if lo <= h < hi:
            return f"{lo}–{hi} px" if hi < 10_000 else f"≥ {lo} px"
    return "?"


def ap_inputs(s: dict, files: list[str], config: str = STUDIED) -> list[tuple]:
    """For average precision: per session B image, the true boxes and every cached detection (score >= 0.05),
    both kept when their feet fall in the annotated counted zones. Threshold-free, unlike points()."""
    import numpy as np

    out = []
    for f in files:
        if f not in s["truth"]:
            continue
        cam = annotated_camera(without_removed(s["cams"][ev.CAMERA[f[:3]]]))
        sz = size(s, f)
        t = [p["box"] for p in s["truth"][f] if p["label"] == "personne"
             and zone_of((p["foot_x"], p["foot_y"]), cam, sz)]
        d = [b for b in s["dets"][config]["images"][f] if zone_of(((b[0] + b[2]) / 2, b[3]), cam, sz)]
        out.append((np.array(t, float).reshape(-1, 4), np.array([b[:4] for b in d], float).reshape(-1, 4),
                    np.array([b[4] for b in d], float)))
    return out


# ADR 0042 rule: comptée if median error <= 20 % and |bias| <= 15 %, tendance if median error <= 35 %, else retirée.
# With fewer than 10 images of at least 5 people in the zone, the median is too fragile: bias and share found decide.
MIN_BUSY_IMAGES = 10


def status_of(error: float | None, bias: float, recall: float, busy_images: int) -> str:
    if busy_images < MIN_BUSY_IMAGES:
        b = abs(bias)
        return "comptée" if b <= .15 and recall >= .85 else "tendance" if b <= .35 and recall >= .70 else "retirée"
    if error <= .20 and abs(bias) <= .15:
        return "comptée"
    return "tendance" if error <= .35 else "retirée"


def zone_status(s: dict, config: str, conf: dict[str, float]) -> dict[str, dict]:
    """Measured status of every zone, removed ones included (ADR 0042): every session B day image, camera
    thresholds conf (short camera name -> threshold), annotated parts of the zones only, without the margin.

    Per zone: median relative error over the images with at least 5 true people in it, bias of the summed counts,
    share of the true people found (one-to-one matching), number of true people and of busy images."""
    files = sorted(f for f in s["truth"] if s["gt"][f]["moment"] in ev.OPERATING)
    pts = points(s, files, conf_of=lambda f: conf[f[:3]], config=config, keep_removed=True)
    errors: dict[str, list[float]] = defaultdict(list)
    tot: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])          # true, counted, found
    for r in pts.values():
        found = {i for i, _, _ in r["pairs"]}
        true, counted = defaultdict(int), defaultdict(int)
        for i, p in enumerate(r["people"]):
            true[p["z"]] += 1
            tot[p["z"]][2] += i in found
        for d in r["dets"]:
            counted[d["z"]] += 1
        for z in set(true) | set(counted):
            tot[z][0] += true[z]
            tot[z][1] += counted[z]
            if true[z] >= 5:
                errors[z].append(abs(counted[z] - true[z]) / true[z])
    out = {}
    for z, (n, c, fo) in sorted(tot.items()):
        err = float(np.median(errors[z])) if errors[z] else None
        bias, recall = (c - n) / n, fo / n
        out[z] = {"status": status_of(err, bias, recall, len(errors[z])), "median_error": None if err is None else round(err, 3),
                  "bias": round(bias, 3), "recall": round(recall, 3), "people": n, "busy_images": len(errors[z])}
    return out


def write_status(res: dict[str, dict], model: str, path: Path = ev.ZONES) -> None:
    """Write the measured status into the zones file, line by line, so that the hand-kept layout (one polygon per
    line) stays as it is and the diff shows only what changed."""
    zid, lines = None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        key = line.strip().split(":", 1)[0].strip('"')
        indent = line[:len(line) - len(line.lstrip())]
        if key == "id":
            zid = json.loads(line.split(":", 1)[1].strip().rstrip(","))
        elif key == "status" and zid in res:
            line = f'{indent}"status": {json.dumps(res[zid]["status"], ensure_ascii=False)},'
        elif key == "measured" and zid in res:
            r = res[zid]
            m = {"median_error": r["median_error"], "bias": r["bias"], "people": r["people"], "model": model}
            line = f'{indent}"measured": {json.dumps(m, ensure_ascii=False)}' + ("," if line.rstrip().endswith(",") else "")
        lines.append(line)
    text = "\n".join(lines) + "\n"
    json.loads(text)                                  # still valid JSON
    path.write_text(text, encoding="utf-8")


def main(argv: list[str]) -> int:
    if argv and argv[0] == "status":
        cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
        name = ev.service_config(cfg)
        res = zone_status(setup(), name, {short: cfg["conf"][key] for short, key in ev.CAMERA.items()})
        print(name)
        for z, r in res.items():
            err = "—" if r["median_error"] is None else f"{r['median_error']:.0%}"
            print(f"{z}  {r['status']:<9} erreur {err:>4}  biais {r['bias']:+.0%}  retrouvés {r['recall']:.0%}  "
                  f"{r['people']} personnes, {r['busy_images']} images à ≥ 5")
        if "--write" in argv:
            write_status(res, name)
            print("written", ev.ZONES)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
