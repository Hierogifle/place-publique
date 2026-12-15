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
from flowview.zones import annotated_camera, load_zones, zone_of

IMAGES = Path("data/reference/images")
CACHE = Path("data/reference/baseline")
GT = Path("data/reference/ground_truth.csv")
ZONES = Path("configs/zones_lesarcs.json")
CAMERA = {"ARC": "arcabulle", "GRZ": "grizzly", "MTB": "mont-blanc"}
OPERATING = {"matin", "midi", "apres-midi"}          # S1 to S4; nuit and crepuscule go to S5
CACHE_CONF = 0.05

# name -> (weights, imgsz, tile or None)
CONFIGS = {
    "yolo26n-640": ("models/yolo26n.pt", 640, None),
    "yolo26n-1280": ("models/yolo26n.pt", 1280, None),
    "yolo26n-tiles1280": ("models/yolo26n.pt", 1280, 1280),
}


def detect(name: str, files: list[str], device: str = "0") -> dict:
    """Person boxes for every image, whole image or by overlapping tiles."""
    from PIL import Image
    from ultralytics import YOLO

    weights, imgsz, tile = CONFIGS[name]
    model = YOLO(weights)
    out = {"config": name, "weights": weights, "imgsz": imgsz, "tile": tile, "conf": CACHE_CONF, "images": {}}
    for i, f in enumerate(files, 1):
        img = Image.open(IMAGES / f).convert("RGB")
        dets = []
        boxes = [(0, 0, img.width, img.height)] if tile is None else tiles(img.width, img.height, tile, 0.25)
        for x0, y0, x1, y1 in boxes:
            crop = img.crop((x0, y0, x1, y1))
            if tile is not None and mostly_grey(crop):
                continue
            r = model.predict(crop, imgsz=imgsz, conf=CACHE_CONF, device=device, classes=[0], verbose=False)[0]
            for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                if tile is not None and cut_by_tile(b, (x0, y0, x1, y1), img.size):
                    continue
                dets.append({"cls": 0, "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        if tile is not None:
            dets = nms(dets)
        out["images"][f] = [[round(v, 1) for v in d["box"]] + [round(d["conf"], 3)] for d in dets]
        print(f"[{i}/{len(files)}] {f}: {len(dets)}", flush=True)
    return out


def load_gt(path: Path = GT) -> dict[str, dict]:
    """Per image: metadata, people per zone and in all zones (incertain included), incertain count."""
    img: dict[str, dict] = {}
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        d = img.setdefault(r["file"], {k: r[k] for k in ("file", "camera", "crowd_level", "moment", "session")}
                           | {"zones": {}, "true": 0, "incertain": 0})
        if r["zone"] == "hors":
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
            cam = cams[CAMERA[f[:3]]]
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
        "S5 détections par image, nuit": mean(pred[f]["pred"] for f in night) if night else float("nan"),
        "n ≥ 5": len(big), "n < 5": len(small), "n haute": len(high), "n nuit": len(night),
    }


THRESHOLDS = {"S1 erreur relative médiane (≥ 5)": (None, 0.20), "S2 MAE (< 5)": (None, 1.5),
              "S3 biais relatif moyen (≥ 5)": (-0.10, 0.10), "S4 erreur relative médiane, haute": (None, 0.25),
              "S5 détections par image, nuit": (None, 0.5)}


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
