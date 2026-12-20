"""Search webcam images for classes other than people, with two open-vocabulary detectors (YOLOE and YOLO-World).

They find what a text names, without training: good to learn *which* objects the images hold, not to count them.
Every box is a lead to check by eye before any annotation. "person", "building" and "ski lift pylon" are there so that
the models have a right answer for what looks like a machine from far away.

Each image is cut into overlapping tiles at full size. Boxes go to data/discovery/<model>.json (image coordinates),
image by image: the script can be stopped and run again, and picks up new images.

    python scripts/find_classes.py yoloe-26l-seg.pt data/discovery/images data/reference/images
    python scripts/find_classes.py yolov8l-worldv2.pt data/discovery/images data/reference/images

Text prompts need the CLIP package (git+https://github.com/ultralytics/CLIP.git), only for this search.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flowview.preannotate import nms, tiles

OUT = ROOT / "data" / "discovery"
CLASSES = ["snow groomer", "snowmobile", "tractor", "car", "truck", "helicopter", "snow cannon", "rescue sled",
           "chairlift chair", "gondola lift cabin", "dog", "tent", "safety net", "paraglider",
           "person", "building", "ski lift pylon"]
TILE, OVERLAP, CONF, BATCH = 1280, 0.2, 0.10, 4
FLAT = 4               # grey levels (standard deviation)


def main() -> None:
    import torch
    from PIL import Image, ImageStat
    from ultralytics import YOLO, YOLOE, YOLOWorld

    Image.MAX_IMAGE_PIXELS = 200_000_000
    weights, folders = sys.argv[1], [Path(p) for p in sys.argv[2:]]
    out = OUT / f"{Path(weights).stem}.json"
    done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    cls = YOLOE if "yoloe" in weights else YOLOWorld if "world" in weights else YOLO
    model = cls(str(ROOT / "models" / weights))
    model.set_classes(CLASSES)
    files = [f for d in folders for f in sorted(d.glob("*.jpg")) if f"{d.parent.name}/{f.name}" not in done]
    print(len(files), "images to scan", flush=True)
    t0 = time.perf_counter()
    for i, f in enumerate(files, 1):
        img = Image.open(f).convert("RGB")
        # a flat tile (clear sky, thick fog) holds nothing to find: skipped
        windows = [w for w in tiles(img.width, img.height, TILE, OVERLAP)
                   if ImageStat.Stat(img.crop(w).convert("L")).stddev[0] >= FLAT]
        found = []
        for k in range(0, len(windows), BATCH):
            chunk = windows[k:k + BATCH]
            res = model.predict([img.crop(tuple(w[:4])) for w in chunk], imgsz=TILE, conf=CONF, device=0, verbose=False)
            for w, r in zip(chunk, res, strict=True):
                for (x0, y0, x1, y1), c, s in zip(r.boxes.xyxy.tolist(), r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), strict=True):
                    found.append({"box": [x0 + w[0], y0 + w[1], x1 + w[0], y1 + w[1]], "cls": c, "conf": s})
        kept: dict[str, list] = {}
        for d in nms(found):
            kept.setdefault(CLASSES[d["cls"]], []).append([*(round(v, 1) for v in d["box"]), round(d["conf"], 3)])
        done[f"{f.parent.parent.name}/{f.name}"] = {"size": img.size, "boxes": kept}
        if i % 10 == 0 or i == len(files):
            tmp = out.with_suffix(".part")
            tmp.write_text(json.dumps(done), encoding="utf-8")
            tmp.replace(out)
            print(f"{i}/{len(files)} {(time.perf_counter() - t0) / i:.1f} s/image", flush=True)
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
