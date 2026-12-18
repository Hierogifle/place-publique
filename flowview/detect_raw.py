"""Raw tiled detections, cached before the merge of duplicates between tiles.

The service cuts a panorama into overlapping tiles, runs the detector on each tile, drops the boxes cut by an inner
tile edge, then merges the duplicates left by the overlap with a greedy NMS at IoU 0.5 (flowview.preannotate.nms).
Here the boxes are cached *before* that merge, at a low confidence, so that the confidence threshold and the merge
IoU can be changed afterwards without running the model again (step 3 of notebook 05, Optuna).

What needs the model again: the tile size, the overlap, the input size and test-time augmentation. Each such
"structure" gets its own cache file, data/reference/baseline/raw/<key>.json (out of Git, coordinates only).

    python -m flowview.detect_raw models/yolo26x.pt --tile 640 --imgsz 1280 --overlap 0.25 [--augment] [--conf 0.05]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from flowview import evaluate as ev
from flowview.preannotate import cut_by_tile, nms, tiles
from flowview.zones import load_zones, touches, zone_bounds

RAW = ev.CACHE / "raw"
SAVE_EVERY = 5


def key(weights: str, tile: int, imgsz: int, overlap: float, augment: bool) -> str:
    return f"{Path(weights).stem}-t{tile}-i{imgsz}-o{round(overlap * 100):02d}" + ("-tta" if augment else "")


def batch_for(weights: str, imgsz: int) -> int:
    """Tiles per forward pass: small models take many, big ones few (8 GB card shared with the live service)."""
    name = Path(weights).stem
    if imgsz <= 960:
        return 8 if "26n" in name or "26s" in name else 4
    return 8 if "26n" in name else 2


def detect(weights: str, files: list[str], tile: int, imgsz: int, overlap: float, augment: bool = False,
           conf: float = ev.CACHE_CONF, device: str = "0", model=None, quiet: bool = False) -> dict:
    """Per image: every person box (image coordinates) and its score, before the merge between tiles.

    Same tiling as the service (ev.detect with zones_only): only the tiles that touch a zone of the camera."""
    from PIL import Image

    model = model or ev.load_model(weights)
    cams = load_zones(ev.ZONES)
    out = {"weights": weights, "tile": tile, "imgsz": imgsz, "overlap": overlap, "augment": augment, "conf": conf,
           "images": {}, "seconds": {}}
    batch = batch_for(weights, imgsz)
    for i, f in enumerate(files, 1):
        t0 = time.perf_counter()
        img = Image.open(ev.IMAGES / f).convert("RGB")
        bounds = zone_bounds(cams[ev.CAMERA[f[:3]]], img.size)
        windows = [w for w in tiles(img.width, img.height, tile, overlap) if touches(w, bounds)]
        boxes = []
        for k in range(0, len(windows), batch):
            chunk = windows[k:k + batch]
            results = model.predict([img.crop(w) for w in chunk], imgsz=imgsz, conf=conf, device=device, classes=[0],
                                    augment=augment, verbose=False)
            for (x0, y0, x1, y1), r in zip(chunk, results):
                for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                    if cut_by_tile(b, (x0, y0, x1, y1), img.size):
                        continue
                    boxes.append([round(b[0] + x0, 1), round(b[1] + y0, 1), round(b[2] + x0, 1), round(b[3] + y0, 1),
                                  round(float(c), 3)])
        out["images"][f] = boxes
        out["seconds"][f] = round(time.perf_counter() - t0, 2)
        if not quiet:
            print(f"[{i}/{len(files)}] {f}: {len(boxes)} raw boxes, {out['seconds'][f]:.1f} s", flush=True)
    return out


def merged(raw: dict, conf: float, iou: float = 0.5) -> dict[str, list[list[float]]]:
    """The service's result from a raw cache: boxes at or above conf, duplicates between tiles merged at iou."""
    out = {}
    for f, boxes in raw["images"].items():
        dets = [{"cls": 0, "conf": b[4], "box": b[:4]} for b in boxes if b[4] >= conf]
        out[f] = [d["box"] + [d["conf"]] for d in nms(dets, iou)]
    return out


def load(name: str) -> dict:
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))


def run(weights: str, tile: int, imgsz: int, overlap: float, augment: bool, conf: float, files: list[str] | None = None,
        model=None, quiet: bool = False) -> dict:
    """Detect on the 240 reference images (or files) unless the cache already holds them; returns the cache."""
    RAW.mkdir(parents=True, exist_ok=True)
    name = key(weights, tile, imgsz, overlap, augment)
    path = RAW / f"{name}.json"
    cached = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    files = files or sorted(ev.load_gt())
    todo = [f for f in files if not cached or f not in cached["images"] or cached["conf"] > conf]
    if not todo:
        return cached
    if not cached or cached["conf"] > conf:
        cached = {"weights": weights, "tile": tile, "imgsz": imgsz, "overlap": overlap, "augment": augment,
                  "conf": conf, "images": {}, "seconds": {}}
    model = model or ev.load_model(weights)
    for k in range(0, len(todo), SAVE_EVERY):      # saved as it goes: an interrupted run loses at most a few images
        res = detect(weights, todo[k:k + SAVE_EVERY], tile, imgsz, overlap, augment, conf, model=model, quiet=quiet)
        cached["images"] |= res["images"]
        cached["seconds"] |= res["seconds"]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cached), encoding="utf-8")
        tmp.replace(path)
    return cached


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("weights")
    p.add_argument("--tile", type=int, default=640)
    p.add_argument("--imgsz", type=int, default=1280)
    p.add_argument("--overlap", type=float, default=0.25)
    p.add_argument("--augment", action="store_true")
    p.add_argument("--conf", type=float, default=ev.CACHE_CONF)
    p.add_argument("--files", help="comma-separated subset")
    a = p.parse_args(argv)
    res = run(a.weights, a.tile, a.imgsz, a.overlap, a.augment, a.conf, a.files.split(",") if a.files else None)
    print(key(a.weights, a.tile, a.imgsz, a.overlap, a.augment), len(res["images"]), "images")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
