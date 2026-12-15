"""Data of notebook 02 (step 1.9): the service's counts and detections, laid out per image, per zone and per person.

Same settings as the service (configs/detector.json, zones v3.1 without the removed zone G3, ADR 0042) and the
same test half as ADR 0041 unless said otherwise. No webcam image is ever returned: only numbers and coordinates.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

from flowview import evaluate as ev
from flowview import quality as q
from flowview import stats
from flowview.zones import annotated_camera, load_zones, without_removed, zone_of

SERVICE = "yolo26n-tiles640x2"
MANIFEST = Path("data/reference/manifest.csv")


def setup() -> dict:
    """Everything the notebook needs, loaded once."""
    gt = ev.load_gt()
    cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
    conf = {s: cfg["conf"][ev.CAMERA[s]] for s in ev.CAMERA}
    dets = {name: json.loads((ev.CACHE / f"{name}.json").read_text(encoding="utf-8"))
            for name in ev.CONFIGS if (ev.CACHE / f"{name}.json").exists()}
    tune, test = ev.split(gt)
    with MANIFEST.open(encoding="utf-8") as fh:
        meta = {r["file"]: r for r in csv.DictReader(fh)}
    return {"gt": gt, "cfg": cfg, "conf": conf, "conf_off": cfg["conf_off_hours"], "dets": dets,
            "rule": ev.conf_rule(conf, cfg["conf_off_hours"], gt), "tune": tune, "test": test, "meta": meta,
            "truth": q.truth_points(), "cams": load_zones(ev.ZONES)}


def images(s: dict, files: list[str], config: str = SERVICE, conf_of=None) -> pd.DataFrame:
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


def zones(s: dict, files: list[str], config: str = SERVICE) -> pd.DataFrame:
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


def points(s: dict, files: list[str], conf_of=None, config: str = SERVICE, keep_removed: bool = False) -> dict:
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
