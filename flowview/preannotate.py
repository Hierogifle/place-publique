"""Pre-annotation of zone crops with a large detector run by tiles (ADR 0029).

The pre-annotation model must be stronger than, and different from, the model under evaluation:
a large detector, high resolution, overlapping tiles, low confidence threshold (deleting a wrong
proposal is cheaper than spotting a missed person). Each detection becomes a point in the middle of
the body (centre of the box, where an annotator naturally clicks, ADR 0032); the feet (bottom-centre)
and the box are kept, because the zone of an object is decided by its feet. Classes (ADR 0031):

    person             -> personne        car   -> voiture
    dog / cat / horse  -> animal          truck -> camion
    (engin_neige: no COCO class)          bus   -> bus

Detections whose feet fall in the greyed-out part of the image (outside every zone) are dropped.

Usage:
    python -m flowview.preannotate data/reference/sessions/A_zones out.json --weights yolo26x.pt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PERSON = 0
OBJECTS = {2: "voiture", 7: "camion", 5: "bus", 16: "animal", 15: "animal", 17: "animal"}
KEEP = {PERSON, *OBJECTS}
GREY = (128, 128, 128)


def tiles(width: int, height: int, size: int, overlap: float) -> list[tuple[int, int, int, int]]:
    """Overlapping tiles covering the whole image (the last row/column is aligned on the border)."""
    step = max(1, int(size * (1 - overlap)))

    def starts(n: int) -> list[int]:
        if n <= size:
            return [0]
        s = list(range(0, n - size, step))
        return s + [n - size]

    return [(x, y, min(x + size, width), min(y + size, height)) for y in starts(height) for x in starts(width)]


def cut_by_tile(box: list[float], tile: tuple[int, int, int, int], size: tuple[int, int], margin: float = 2) -> bool:
    """True if a box (tile coordinates) touches an edge of the tile that is not an image border."""
    x0, y0, x1, y1 = tile
    w, h = x1 - x0, y1 - y0
    return ((box[0] <= margin and x0 > 0) or (box[1] <= margin and y0 > 0)
            or (box[2] >= w - margin and x1 < size[0]) or (box[3] >= h - margin and y1 < size[1]))


def iou(a: list[float], b: list[float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def nms(dets: list[dict], thr: float = 0.5) -> list[dict]:
    """Greedy per-class non-maximum suppression, to merge duplicates from overlapping tiles.

    By decreasing confidence, a box is kept unless a kept box of its class overlaps it with IoU >= thr. Same
    result as the pairwise loop, vectorised: each kept box suppresses the later boxes it overlaps."""
    import numpy as np

    order = sorted(range(len(dets)), key=lambda i: -dets[i]["conf"])
    if not order:
        return []
    boxes = np.array([dets[i]["box"] for i in order], float)
    cls = np.array([dets[i]["cls"] for i in order])
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    alive = np.ones(len(order), bool)
    keep = []
    for k in range(len(order)):
        if not alive[k]:
            continue
        keep.append(order[k])
        rest = np.nonzero(alive[k + 1:])[0] + k + 1
        rest = rest[cls[rest] == cls[k]]
        if not len(rest):
            continue
        b = boxes[rest]
        ix = np.clip(np.minimum(b[:, 2], boxes[k, 2]) - np.maximum(b[:, 0], boxes[k, 0]), 0, None)
        iy = np.clip(np.minimum(b[:, 3], boxes[k, 3]) - np.maximum(b[:, 1], boxes[k, 1]), 0, None)
        inter = ix * iy
        union = area[rest] + area[k] - inter
        overlap = np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)
        alive[rest[overlap >= thr]] = False
    return [dets[i] for i in keep]


def classify_people(dets: list[dict]) -> list[dict]:
    """Turn COCO boxes into our classes: every person is 'personne' (ADR 0031)."""
    out = []
    for d in dets:
        if d["cls"] == PERSON:
            out.append({**d, "label": "personne"})
        elif d["cls"] in OBJECTS:
            out.append({**d, "label": OBJECTS[d["cls"]]})
    return out


def body_and_feet(box: list[float], height: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """Point in the middle of the body (box centre) and point at the feet (bottom-centre, inside the image)."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    return (cx, (y0 + y1) / 2), (cx, min(y1, height - 1))


def mostly_grey(crop, share: float = 0.98, tol: int = 6) -> bool:
    """True if almost the whole tile is the grey outside every zone: nothing to detect there."""
    small = crop.resize((max(1, crop.width // 8), max(1, crop.height // 8)))
    px = list(small.getdata())
    grey = sum(1 for p in px if all(abs(c - g) <= tol for c, g in zip(p[:3], GREY)))
    return grey >= share * len(px)


def is_grey(img, x: float, y: float, tol: int = 6) -> bool:
    px = img.getpixel((min(int(x), img.width - 1), min(int(y), img.height - 1)))
    return all(abs(c - g) <= tol for c, g in zip(px[:3], GREY))


def run(paths: list[Path], weights: str, tile: int, overlap: float, conf: float, device: str,
        imgsz: int | None = None) -> dict:
    """imgsz > tile enlarges each tile before detection (a second pass for small, far-away people)."""
    from PIL import Image
    from ultralytics import YOLO

    model = YOLO(weights)
    imgsz = imgsz or tile
    result: dict = {"weights": weights, "tile": tile, "imgsz": imgsz, "overlap": overlap, "conf": conf, "images": {}}
    for i, path in enumerate(paths, 1):
        img = Image.open(path).convert("RGB")
        dets = []
        for x0, y0, x1, y1 in tiles(img.width, img.height, tile, overlap):
            crop = img.crop((x0, y0, x1, y1))
            if mostly_grey(crop):
                continue
            r = model.predict(crop, imgsz=imgsz, conf=conf, device=device,
                              classes=sorted(KEEP), verbose=False)[0]
            for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                if cut_by_tile(b, (x0, y0, x1, y1), img.size):
                    continue    # truncated by an inner tile edge: the overlapping tile sees it whole
                dets.append({"cls": int(k), "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        points = []
        for d in classify_people(nms(dets)):
            (cx, cy), (fx, fy) = body_and_feet(d["box"], img.height)
            if not is_grey(img, fx, fy):
                points.append({"label": d["label"], "x": round(cx, 1), "y": round(cy, 1),
                               "foot_x": round(fx, 1), "foot_y": round(fy, 1),
                               "box": [round(v, 1) for v in d["box"]], "conf": round(d["conf"], 3)})
        result["images"][path.name] = points
        print(f"[{i}/{len(paths)}] {path.name}: {len(points)} points", flush=True)
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Pre-annotate zone crops with a large tiled detector.")
    ap.add_argument("images_dir")
    ap.add_argument("out")
    ap.add_argument("--weights", default="yolo26x.pt")
    ap.add_argument("--tile", type=int, default=1280)
    ap.add_argument("--overlap", type=float, default=0.25)
    ap.add_argument("--conf", type=float, default=0.20)
    ap.add_argument("--device", default="0")
    ap.add_argument("--imgsz", type=int, default=None, help="detection size; above --tile, tiles are enlarged")
    a = ap.parse_args(argv[1:])
    paths = sorted(Path(a.images_dir).glob("*.jpg"))
    res = run(paths, a.weights, a.tile, a.overlap, a.conf, a.device, a.imgsz)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{sum(len(v) for v in res['images'].values())} points -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
