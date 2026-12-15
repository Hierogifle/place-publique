"""Where can the model be trusted? A quality map per camera, and a mask that keeps only those places (ADR 0042).

Each image is cut into a grid in relative coordinates (the panoramas shift a little between shots, so a cell is
a region of the view, not a pixel). On session B, where every true person keeps its feet and box:
- recall of a cell = true people found / true people whose feet are in it;
- precision of a cell = detections matched to a true person / detections whose feet are in it.
A cell is kept when both reach the target on enough people. The map is built on the tuning half only and judged
on the test half, so the gain cannot come from fitting the images that judge it.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from PIL import Image

from flowview import evaluate as ev
from flowview.zones import annotated_camera, load_zones, zone_of

TRUTH = Path("data/reference/sessions/B_reference_corrige.json")
COLS, ROWS = 40, 8


def truth_points(path: Path = TRUTH) -> dict[str, list[dict]]:
    return json.loads(path.read_text(encoding="utf-8"))["images"]


def match(people: list[dict], dets: list[list[float]]) -> tuple[list[bool], list[bool]]:
    """One-to-one greedy matching, closest pairs first: a detection matches a person when its feet are within
    max(8, 0.7 h) of the person's feet (h = the person's box height). Returns found flags and matched flags."""
    pairs = []
    for i, p in enumerate(people):
        h = p["box"][3] - p["box"][1]
        r = max(8.0, 0.7 * h)
        for j, (x0, y0, x1, y1, _) in enumerate(dets):
            d2 = ((x0 + x1) / 2 - p["foot_x"]) ** 2 + (y1 - p["foot_y"]) ** 2
            if d2 <= r * r:
                pairs.append((d2, i, j))
    found, used = [False] * len(people), [False] * len(dets)
    for _, i, j in sorted(pairs):
        if not found[i] and not used[j]:
            found[i] = used[j] = True
    return found, used


def cell(x: float, y: float, size: tuple[int, int]) -> tuple[int, int]:
    return min(COLS - 1, int(x / size[0] * COLS)), min(ROWS - 1, int(y / size[1] * ROWS))


def in_zone_items(f: str, dets: dict, conf: float, truth: dict[str, list[dict]]):
    """True people and detections of one session B image whose feet fall in an annotated zone part."""
    cam = annotated_camera(load_zones(ev.ZONES)[ev.CAMERA[f[:3]]])
    size = Image.open(ev.IMAGES / f).size
    people = [p for p in truth[f] if p["label"] == "personne" and zone_of((p["foot_x"], p["foot_y"]), cam, size)]
    boxes = [b for b in dets["images"][f] if b[4] >= conf and zone_of(((b[0] + b[2]) / 2, b[3]), cam, size)]
    return people, boxes, size


def quality_grid(dets: dict, gt: dict[str, dict], files: list[str], conf_of, truth=None) -> dict[str, dict]:
    """Per camera and cell: true people, found, detections, matched (day images of session B among files)."""
    truth = truth or truth_points()
    grid: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    for f in files:
        if f not in truth or gt[f]["moment"] not in ev.OPERATING:
            continue
        people, boxes, size = in_zone_items(f, dets, conf_of(f), truth)
        found, used = match(people, boxes)
        g = grid[f[:3]]
        for p, ok in zip(people, found):
            c = g[cell(p["foot_x"], p["foot_y"], size)]
            c[0] += 1
            c[1] += ok
        for b, ok in zip(boxes, used):
            c = g[cell((b[0] + b[2]) / 2, b[3], size)]
            c[2] += 1
            c[3] += ok
    return {k: dict(v) for k, v in grid.items()}


def mask_of(grid: dict[str, dict], target: float = 0.85, min_people: int = 10) -> dict[str, set]:
    """Cells kept: recall and precision both >= target, on at least min_people true people."""
    keep = {}
    for camera, cells in grid.items():
        keep[camera] = {k for k, (n, found, d, matched) in cells.items()
                        if n >= min_people and found / n >= target and d and matched / d >= target}
    return keep


def counts_in_mask(dets: dict, gt: dict[str, dict], files: list[str], conf_of, keep: dict[str, set] | None,
                   truth=None) -> tuple[dict, dict]:
    """True and counted people per image, inside the zones and (if keep is given) inside the kept cells.

    Returns gt-like and pred-like dicts that ev.scores() accepts."""
    truth = truth or truth_points()
    sub_gt, pred = {}, {}
    for f in files:
        if f not in truth:
            continue
        people, boxes, size = in_zone_items(f, dets, conf_of(f), truth)
        k = keep.get(f[:3], set()) if keep is not None else None
        n_true = sum(1 for p in people if k is None or cell(p["foot_x"], p["foot_y"], size) in k)
        n_pred = sum(1 for b in boxes if k is None or cell((b[0] + b[2]) / 2, b[3], size) in k)
        sub_gt[f] = gt[f] | {"true": n_true}
        pred[f] = {"pred": n_pred, "zones": {}}
    return sub_gt, pred


def factors(grid: dict[str, dict], min_people: int = 10) -> dict[str, dict]:
    """Correction factor per cell = precision / recall (expected true people per detection); cells with too few
    people take their camera's factor. A detection in a cell then counts for that factor instead of 1."""
    out = {}
    for camera, cells in grid.items():
        n, found, d, matched = (sum(c[i] for c in cells.values()) for i in range(4))
        default = (matched / d) / (found / n)
        out[camera] = {"default": default} | {k: (m / dd) / (fo / nn) for k, (nn, fo, dd, m) in cells.items()
                                              if nn >= min_people and fo and dd}
    return out


def corrected_counts(dets: dict, gt: dict[str, dict], files: list[str], conf_of, fac: dict[str, dict],
                     truth=None) -> tuple[dict, dict]:
    """Like counts_in_mask without a mask, each detection weighted by its cell's factor (rounded per image)."""
    truth = truth or truth_points()
    sub_gt, pred = {}, {}
    for f in files:
        if f not in truth:
            continue
        people, boxes, size = in_zone_items(f, dets, conf_of(f), truth)
        fc = fac.get(f[:3], {"default": 1.0})
        est = sum(fc.get(cell((b[0] + b[2]) / 2, b[3], size), fc["default"]) for b in boxes)
        sub_gt[f] = gt[f] | {"true": len(people)}
        pred[f] = {"pred": round(est) if gt[f]["moment"] in ev.OPERATING else len(boxes), "zones": {}}
    return sub_gt, pred


RELIABILITY = Path("configs/reliability_lesarcs.json")
DETECTOR = Path("configs/detector.json")
LEVELS = ((0.85, "fiable"), (0.70, "indicative"))
MIN_ZONE_PEOPLE = 30


def level(recall: float, precision: float, n: int) -> str:
    if n < MIN_ZONE_PEOPLE:
        return "inconnue"
    for floor, name in LEVELS:
        if recall >= floor and precision >= floor:
            return name
    return "faible"


def reliability(dets: dict, gt: dict[str, dict], truth=None) -> dict:
    """What the dashboard shows (ADR 0042): recall and precision per cell and per zone, with the service's own
    thresholds, on every day image of session B. A calibration for display, never used to score the model."""
    truth = truth or truth_points()
    cfg = json.loads(DETECTOR.read_text(encoding="utf-8"))
    conf_of = lambda f: cfg["conf"].get(ev.CAMERA[f[:3]], cfg["conf"]["default"])
    files = sorted(f for f in truth if gt[f]["moment"] in ev.OPERATING)
    grid = quality_grid(dets, gt, files, conf_of, truth)
    zones: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for f in files:
        people, boxes, size = in_zone_items(f, dets, conf_of(f), truth)
        found, used = match(people, boxes)
        cam = annotated_camera(load_zones(ev.ZONES)[ev.CAMERA[f[:3]]])
        for p, ok in zip(people, found):
            z = zones[zone_of((p["foot_x"], p["foot_y"]), cam, size)]
            z[0] += 1
            z[1] += ok
        for b, ok in zip(boxes, used):
            z = zones[zone_of(((b[0] + b[2]) / 2, b[3]), cam, size)]
            z[2] += 1
            z[3] += ok
    out = {"_doc": "Model reliability per cell and per zone, measured on session B (python -m flowview.quality). "
                   "Recall = true people found; precision = detections that are real people. ADR 0042.",
           "grid": [COLS, ROWS], "images": len(files), "cameras": {}}
    for short, key in ev.CAMERA.items():
        cells = [[cx, cy, round(fo / n, 3), round(m / d, 3) if d else None, n]
                 for (cx, cy), (n, fo, d, m) in sorted(grid.get(short, {}).items()) if n >= 10]
        zs = {}
        for zid, (n, fo, d, m) in sorted(zones.items()):
            if zid.startswith(short):
                r, p = fo / n if n else 0.0, m / d if d else 0.0
                zs[zid] = {"recall": round(r, 3), "precision": round(p, 3), "people": n, "level": level(r, p, n)}
        out["cameras"][key] = {"cells": cells, "zones": zs}
    return out


if __name__ == "__main__":
    gt = ev.load_gt()
    name = ev.service_config(json.loads(DETECTOR.read_text(encoding="utf-8")))
    dets = json.loads((ev.CACHE / f"{name}.json").read_text(encoding="utf-8"))
    RELIABILITY.write_text(json.dumps(reliability(dets, gt), ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", RELIABILITY)
