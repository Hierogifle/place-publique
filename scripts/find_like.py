"""Search webcam images for machines that look like given examples (YOLOE, visual prompt).

Naming the classes does not work here: YOLOE and YOLO-World give 3 to 8 % to a snow groomer that fills 400 px
(scripts/find_classes.py). Showing real examples works better. The examples are machines checked by eye, listed in
data/discovery/examples.json: {"file": ..., "box": [x0, y0, x1, y1], "class": ...}; they are pasted on one snow-grey
canvas. Every image is searched at half size (near machines) then full size (far ones). Boxes go to
data/discovery/like.json; every one is a lead to check by eye. Images already in that file are not searched
again: delete it after changing the examples.

    python scripts/find_like.py [--follow]      # --follow: keep up with collect_discovery.py until it is done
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
TILE, OVERLAP, CONF, BATCH, CANVAS = 1280, 0.2, 0.05, 4, 1280
FLAT = 4             # a tile with less contrast than this (clear sky, thick fog) is skipped
QUIET_S = 120        # --follow stops after this long without a new image


def canvas(examples: list[dict], names: list[str]):
    """The examples side by side on grey, each with some of its own background, and their boxes on that canvas."""
    from PIL import Image

    sheet, boxes, ids = Image.new("RGB", (CANVAS, CANVAS), (160, 160, 162)), [], []
    cell = CANVAS // 2
    for i, e in enumerate(examples[:4]):
        x0, y0, x1, y1 = e["box"]
        img = Image.open(OUT / "images" / e["file"]).convert("RGB")
        m = 0.3 * max(x1 - x0, y1 - y0)
        left, top = max(0, x0 - m), max(0, y0 - m)
        crop = img.crop((int(left), int(top), int(min(img.width, x1 + m)), int(min(img.height, y1 + m))))
        k = min((cell - 20) / crop.width, (cell - 20) / crop.height)
        crop = crop.resize((int(crop.width * k), int(crop.height * k)))
        ox, oy = (i % 2) * cell + 10, (i // 2) * cell + 10
        sheet.paste(crop, (ox, oy))
        boxes.append([ox + (x0 - left) * k, oy + (y0 - top) * k, ox + (x1 - left) * k, oy + (y1 - top) * k])
        ids.append(names.index(e["class"]))
    return sheet, boxes, ids


def main() -> None:
    import numpy as np
    from PIL import Image, ImageStat
    from ultralytics import YOLOE
    from ultralytics.models.yolo.yoloe import YOLOEVPSegPredictor

    Image.MAX_IMAGE_PIXELS = 200_000_000
    examples = json.loads((OUT / "examples.json").read_text(encoding="utf-8"))
    names = list(dict.fromkeys(e["class"] for e in examples))
    sheet, boxes, ids = canvas(examples, names)
    ref = OUT / "examples_canvas.png"
    sheet.save(ref)
    model = YOLOE(str(ROOT / "models" / "yoloe-26l-seg.pt"))
    model.predict(str(ref), refer_image=str(ref), visual_prompts={"bboxes": np.array(boxes, float), "cls": np.array(ids)},
                  predictor=YOLOEVPSegPredictor, imgsz=TILE, device=0, verbose=False)
    out = OUT / "like.json"
    done: dict[str, dict] = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}      # resumes
    before = len(done)
    last, t0 = time.monotonic(), time.perf_counter()
    while True:
        todo = [f for f in sorted((OUT / "images").glob("*.jpg")) if f"discovery/{f.name}" not in done]
        if not todo:
            if "--follow" not in sys.argv or time.monotonic() - last > QUIET_S:
                break
            time.sleep(10)
            continue
        for f in todo:
            full, found = Image.open(f).convert("RGB"), []
            for scale in (2, 1):
                img = full if scale == 1 else full.resize((full.width // scale, full.height // scale))
                windows = [w for w in tiles(img.width, img.height, TILE, OVERLAP)
                           if ImageStat.Stat(img.crop(w).convert("L")).stddev[0] >= FLAT]
                for k in range(0, len(windows), BATCH):
                    chunk = windows[k:k + BATCH]
                    res = model.predict([img.crop(w) for w in chunk], imgsz=TILE, conf=CONF, device=0, verbose=False)
                    for w, r in zip(chunk, res, strict=True):
                        for b, c, s in zip(r.boxes.xyxy.tolist(), r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), strict=True):
                            found.append({"box": [(b[j] + w[j % 2]) * scale for j in range(4)], "cls": c, "conf": s})
            kept: dict[str, list] = {}
            for d in nms(found):
                kept.setdefault(names[d["cls"]], []).append([*(round(v, 1) for v in d["box"]), round(d["conf"], 3)])
            done[f"discovery/{f.name}"] = {"size": full.size, "boxes": kept}
            if len(done) % 10 == 0:
                out.write_text(json.dumps(done), encoding="utf-8")
                print(len(done), f"{(time.perf_counter() - t0) / (len(done) - before):.1f} s/image", flush=True)
        last = time.monotonic()
    out.write_text(json.dumps(done), encoding="utf-8")
    print("done", len(done))


if __name__ == "__main__":
    main()
