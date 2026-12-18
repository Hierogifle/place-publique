"""Step 1.5: count people with a detector and score it against the ground truth (docs/evaluation.md).

Detections are cached once per configuration at a low confidence (0.05), so any confidence threshold
can be scored without running the model again. A detection is counted in the v3 zone of its feet
(bottom-centre of the box, ADR 0032 and 0034); detections outside every zone are ignored, exactly as
in the ground truth.

Usage:
    python -m flowview.evaluate detect yolo26n-640       # run one configuration, write the cache
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from flowview.preannotate import cut_by_tile, mostly_grey, nms, tiles
from flowview.zones import annotated_camera, load_zones, touches, without_removed, zone_bounds, zone_of

IMAGES = Path("data/reference/images")
CACHE = Path("data/reference/baseline")
GT = Path("data/reference/ground_truth.csv")
ZONES = Path("configs/zones_lesarcs.json")
CAMERA = {"ARC": "arcabulle", "GRZ": "grizzly", "MTB": "mont-blanc"}
OPERATING = {"matin", "midi", "apres-midi"}          # S1 to S4; nuit and crepuscule go to S5
CACHE_CONF = 0.05

# name -> (weights, imgsz, tile or None, only the tiles that overlap a zone)
CONFIGS = {
    "yolo26n-640": ("models/yolo26n.pt", 640, None, False),
    "yolo26n-1280": ("models/yolo26n.pt", 1280, None, False),
    "yolo26n-tiles1280": ("models/yolo26n.pt", 1280, 1280, False),
    # small tiles enlarged twice: far-away people become twice as tall for the model (ADR 0041)
    "yolo26n-tiles640x2": ("models/yolo26n.pt", 1280, 640, True),
    # step 1.10 (ADR 0044): bigger models and another family, same tiles as the service
    "yolo26s-tiles640x2": ("models/yolo26s.pt", 1280, 640, True),
    "yolo26m-tiles640x2": ("models/yolo26m.pt", 1280, 640, True),
    "rtdetr-l-tiles640x2": ("models/rtdetr-l.pt", 1280, 640, True),
}
BATCH = 16


def service_config(cfg: dict) -> str:
    """Name of the configuration above that runs like the service settings cfg (configs/detector.json)."""
    for name, (weights, imgsz, tile, zones_only) in CONFIGS.items():
        if (weights, imgsz, tile, zones_only) == (cfg["weights"], cfg["imgsz"], cfg["tile"], cfg["zones_only"]):
            return name
    raise KeyError(f"no evaluated configuration matches {cfg['weights']}, imgsz {cfg['imgsz']}, tile {cfg['tile']}")
BATCH_BIG = 2          # bigger models: 16 tiles of 1 280 px overflow 8 GB of GPU memory and slow down tenfold


def load_model(weights: str):
    """YOLO, or RT-DETR (a transformer detector, same COCO classes) when the weights say so."""
    from ultralytics import RTDETR, YOLO

    return RTDETR(weights) if "rtdetr" in Path(weights).name else YOLO(weights)


def detect(name: str, files: list[str], device: str = "0", model=None, quiet: bool = False) -> dict:
    """Person boxes for every image, whole image or by overlapping tiles."""
    from PIL import Image

    weights, imgsz, tile, zones_only = CONFIGS[name]
    model = model or load_model(weights)
    cams = load_zones(ZONES)
    out = {"config": name, "weights": weights, "imgsz": imgsz, "tile": tile, "zones_only": zones_only,
           "conf": CACHE_CONF, "images": {}}
    for i, f in enumerate(files, 1):
        img = Image.open(IMAGES / f).convert("RGB")
        dets = []
        windows = [(0, 0, img.width, img.height)] if tile is None else tiles(img.width, img.height, tile, 0.25)
        if zones_only:
            bounds = zone_bounds(cams[CAMERA[f[:3]]], img.size)
            windows = [w for w in windows if touches(w, bounds)]
        crops = []
        for w in windows:
            crop = img.crop(w)
            if tile is not None and not zones_only and mostly_grey(crop):
                continue
            crops.append((w, crop))
        batch = (BATCH if "yolo26n" in weights else BATCH_BIG) if zones_only else 1
        for k in range(0, len(crops), batch):
            chunk = crops[k:k + batch]
            results = model.predict([c for _, c in chunk], imgsz=imgsz, conf=CACHE_CONF, device=device, classes=[0],
                                    verbose=False)
            for ((x0, y0, x1, y1), _), r in zip(chunk, results):
                for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                    if tile is not None and cut_by_tile(b, (x0, y0, x1, y1), img.size):
                        continue
                    dets.append({"cls": 0, "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        if tile is not None:
            dets = nms(dets)
        out["images"][f] = [[round(v, 1) for v in d["box"]] + [round(d["conf"], 3)] for d in dets]
        if not quiet:
            print(f"[{i}/{len(files)}] {f}: {len(dets)}", flush=True)
    return out


def load_gt(path: Path = GT) -> dict[str, dict]:
    """Per image: metadata, people per zone and in all zones (incertain included), incertain count."""
    img: dict[str, dict] = {}
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    removed = {z["id"] for c in load_zones(ZONES).values() for z in c["zones"] if z.get("status") == "retirée"}
    for r in rows:
        d = img.setdefault(r["file"], {k: r[k] for k in ("file", "camera", "crowd_level", "moment", "session")}
                           | {"zones": {}, "true": 0, "incertain": 0})
        if r["zone"] == "hors" or r["zone"] in removed:     # removed zones are not counted (ADR 0042)
            continue
        d["zones"][r["zone"]] = int(r["personne"])
        d["true"] += int(r["personne"])
        d["incertain"] += int(r["incertain"])
    return img


def count(dets: dict, gt: dict[str, dict], conf: float) -> dict[str, dict]:
    """People counted per image and per zone at a confidence threshold."""
    from PIL import Image

    cams = load_zones(ZONES)
    out = {}
    for f, boxes in dets["images"].items():
        size = Image.open(IMAGES / f).size
        zones: dict[str, int] = defaultdict(int)
        for x0, y0, x1, y1, c in boxes:
            if c < conf:
                continue
            cam = without_removed(cams[CAMERA[f[:3]]])
            if gt[f]["session"] == "B":
                cam = annotated_camera(cam)    # compare on what was annotated (ADR 0039)
            z = zone_of(((x0 + x1) / 2, y1), cam, size)
            if z:
                zones[z] += 1
        out[f] = {"zones": dict(zones), "pred": sum(zones.values())}
    return out


def scores(gt: dict[str, dict], pred: dict[str, dict]) -> dict[str, float]:
    """S1 to S5 of docs/evaluation.md, on the images present in both."""
    day = [f for f in pred if gt[f]["moment"] in OPERATING]
    night = [f for f in pred if gt[f]["moment"] not in OPERATING]
    big = [f for f in day if gt[f]["true"] >= 5]
    small = [f for f in day if gt[f]["true"] < 5]
    high = [f for f in big if gt[f]["crowd_level"] == "haute"]
    rel = lambda fs: [abs(pred[f]["pred"] - gt[f]["true"]) / gt[f]["true"] for f in fs]
    return {
        "S1 erreur relative médiane (≥ 5)": median(rel(big)) if big else float("nan"),
        "S2 MAE (< 5)": mean(abs(pred[f]["pred"] - gt[f]["true"]) for f in small) if small else float("nan"),
        "S3 biais relatif moyen (≥ 5)": mean((pred[f]["pred"] - gt[f]["true"]) / gt[f]["true"] for f in big)
        if big else float("nan"),
        "S4 erreur relative médiane, haute": median(rel(high)) if high else float("nan"),
        "S5 détections en trop par image, hors exploitation": excess_off_hours(gt, pred),
        "n ≥ 5": len(big), "n < 5": len(small), "n haute": len(high), "n nuit": len(night),
    }


THRESHOLDS = {"S1 erreur relative médiane (≥ 5)": (None, 0.20), "S2 MAE (< 5)": (None, 1.5),
              "S3 biais relatif moyen (≥ 5)": (-0.10, 0.10), "S4 erreur relative médiane, haute": (None, 0.25),
              "S5 détections en trop par image, hors exploitation": (None, 0.5)}


def passes(name: str, value: float) -> bool:
    lo, hi = THRESHOLDS[name]
    return (lo is None or value >= lo) and value <= hi


SIZE_BINS = [(0, 10), (10, 20), (20, 40), (40, 80), (80, 10_000)]


def recall_by_height(dets: dict, conf: float, truth: Path = Path("data/reference/sessions/B_reference_corrige.json")):
    """Share of true people found, by person height in pixels (session B, where every point keeps its box).

    A true person is found when a detection has its centre within max(8, 0.7 h) of the true point."""
    images = json.loads(truth.read_text(encoding="utf-8"))["images"]
    found, total = defaultdict(int), defaultdict(int)
    for f, pts in images.items():
        boxes = [b for b in dets["images"].get(f, []) if b[4] >= conf]
        centres = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes]
        for p in pts:
            if p["label"] != "personne":
                continue
            h = p["box"][3] - p["box"][1]
            k = next(i for i, (lo, hi) in enumerate(SIZE_BINS) if lo <= h < hi)
            total[k] += 1
            r = max(8.0, 0.7 * h)
            found[k] += any((cx - p["x"]) ** 2 + (cy - p["y"]) ** 2 <= r * r for cx, cy in centres)
    return [{"hauteur (px)": f"{lo}-{hi}" if hi < 10_000 else f"{lo}+", "personnes": total[k],
             "trouvées": found[k], "rappel": found[k] / total[k] if total[k] else float("nan")}
            for k, (lo, hi) in enumerate(SIZE_BINS)]


def median_height(truth: Path = Path("data/reference/sessions/B_reference_corrige.json")) -> dict[str, float]:
    """Median height of the true people of each session B image (a size proxy for the error analysis)."""
    images = json.loads(truth.read_text(encoding="utf-8"))["images"]
    out = {}
    for f, pts in images.items():
        hs = [p["box"][3] - p["box"][1] for p in pts if p["label"] == "personne"]
        out[f] = median(hs) if hs else float("nan")
    return out


def union(*runs: dict) -> dict:
    """Detections of several runs merged per image, duplicates removed by NMS (same rule as the tiles)."""
    out = {"config": "+".join(r["config"] for r in runs), "images": {}}
    for f in runs[0]["images"]:
        dets = [{"cls": 0, "conf": b[4], "box": b[:4]} for r in runs for b in r["images"][f]]
        out["images"][f] = [d["box"] + [d["conf"]] for d in nms(dets)]
    return out


def split(gt: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Two halves for tuning and testing: every other image within each camera x moment x crowd level."""
    strata: dict[tuple, list[str]] = defaultdict(list)
    for f in sorted(gt):
        g = gt[f]
        strata[(g["camera"], g["moment"], g["crowd_level"])].append(f)
    tune, test = [], []
    for fs in strata.values():
        tune += fs[0::2]
        test += fs[1::2]
    return sorted(tune), sorted(test)


def excess_off_hours(gt: dict[str, dict], pred: dict[str, dict]) -> float:
    """S5 (ADR 0041): detections beyond the true count, per image outside opening hours."""
    off = [f for f in pred if gt[f]["moment"] not in OPERATING]
    return mean(max(0, pred[f]["pred"] - gt[f]["true"]) for f in off) if off else float("nan")


GRID = [round(0.05 * k, 2) for k in range(3, 15)]


def counted(dets: dict, gt: dict[str, dict], files: list[str], conf_of) -> dict[str, dict]:
    """count() on some images, each with its own threshold conf_of(file)."""
    sub = {"images": {f: dets["images"][f] for f in files}}
    by_conf: dict[float, dict] = {}
    out = {}
    for f in files:
        c = conf_of(f)
        if c not in by_conf:
            by_conf[c] = count(sub, gt, c)
        out[f] = by_conf[c][f]
    return out


def detections_off_hours(gt: dict[str, dict], pred: dict[str, dict]) -> float:
    """S5 before ADR 0041, kept for comparison: every detection outside opening hours, true people included."""
    off = [f for f in pred if gt[f]["moment"] not in OPERATING]
    return mean(pred[f]["pred"] for f in off) if off else float("nan")


def tune(dets: dict, gt: dict[str, dict], files: list[str]) -> tuple[dict[str, float], float]:
    """Thresholds chosen on these images only (ADR 0041).

    Day, camera after camera: most of S1 to S4 passed, then smallest |S3|. Off hours: lowest threshold whose
    excess (S5) stays within 0.5."""
    s4 = list(THRESHOLDS)[:4]
    conf: dict[str, float] = {}
    for cam in ("ARC", "GRZ", "MTB"):
        def key(c, cam=cam):
            trial = conf | {cam: c}
            fs = [f for f in files if f[:3] in trial and gt[f]["moment"] in OPERATING]
            sc = scores(gt, counted(dets, gt, fs, lambda f: trial[f[:3]]))
            return -sum(passes(n, sc[n]) for n in s4), abs(sc["S3 biais relatif moyen (≥ 5)"])
        conf[cam] = min(GRID, key=key)
    off = [c for c in GRID if excess_off_hours(gt, counted(dets, gt, files, lambda f, c=c: c)) <= 0.5]
    return conf, (min(off) if off else GRID[-1])


def conf_rule(conf: dict[str, float], conf_off: float, gt: dict[str, dict]):
    return lambda f: conf[f[:3]] if gt[f]["moment"] in OPERATING else conf_off


def main(argv: list[str]) -> int:
    if len(argv) in (2, 3) and argv[0] == "detect":
        # optional shard "i/k": every k-th image from the i-th, to use several CPU cores (merge afterwards)
        files = sorted(load_gt())
        i, k = map(int, argv[2].split("/")) if len(argv) == 3 else (0, 1)
        CACHE.mkdir(parents=True, exist_ok=True)
        res = detect(argv[1], files[i::k])
        suffix = f".part{i}of{k}" if k > 1 else ""
        (CACHE / f"{argv[1]}{suffix}.json").write_text(json.dumps(res), encoding="utf-8")
        return 0
    if len(argv) == 3 and argv[0] == "merge":
        k = int(argv[2])
        parts = [json.loads((CACHE / f"{argv[1]}.part{i}of{k}.json").read_text(encoding="utf-8")) for i in range(k)]
        merged = parts[0] | {"images": {f: v for p in parts for f, v in p["images"].items()}}
        (CACHE / f"{argv[1]}.json").write_text(json.dumps(merged), encoding="utf-8")
        print(len(merged["images"]), "images")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
