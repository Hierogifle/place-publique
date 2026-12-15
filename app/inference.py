"""Inference: image in, counts per class (and per zone) plus an annotated image with people blurred.

The detector runs by overlapping tiles on large panoramas (step 1.5 showed that a whole 18 000 px panorama
shrunk to 640 or 1 280 px leaves people a few pixels tall). Blurring is done here, on the server, before the
image is stored or shown: no unblurred person ever leaves this module.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from flowview.preannotate import cut_by_tile, nms, tiles
from flowview.zones import load_zones, zone_of

COCO = {0: "personne", 2: "voiture", 7: "camion", 5: "bus", 15: "animal", 16: "animal", 17: "animal"}
CLASSES = ["personne", "voiture", "camion", "bus", "animal"]
ZONES_FILE = Path("configs/zones_lesarcs.json")
DISPLAY_WIDTH = 2400


@dataclass
class Result:
    counts: dict[str, int]
    zones: dict[str, int]
    boxes: list[tuple[str, float, list[float]]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.counts.get("personne", 0)


class Detector:
    def __init__(self, weights: str = "models/yolo26n.pt", imgsz: int = 1280, tile: int | None = 1280,
                 conf: float = 0.25, device: str | None = None):
        self.weights, self.imgsz, self.tile, self.conf, self.device = weights, imgsz, tile, conf, device
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            from ultralytics import YOLO
            self._model = YOLO(self.weights)
        return self._model

    def detect(self, img: Image.Image) -> list[tuple[str, float, list[float]]]:
        with self._lock:
            model = self._load()
            windows = [(0, 0, img.width, img.height)] if not self.tile or max(img.size) <= self.tile \
                else tiles(img.width, img.height, self.tile, 0.25)
            dets = []
            for x0, y0, x1, y1 in windows:
                r = model.predict(img.crop((x0, y0, x1, y1)), imgsz=self.imgsz, conf=self.conf, device=self.device,
                                  classes=sorted(COCO), verbose=False)[0]
                for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                    if len(windows) > 1 and cut_by_tile(b, (x0, y0, x1, y1), img.size):
                        continue
                    dets.append({"cls": int(k), "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        return [(COCO[d["cls"]], d["conf"], d["box"]) for d in nms(dets)]


def count(img: Image.Image, detector, classes: list[str], zones_key: str | None = None) -> Result:
    """Count the chosen classes; with a zones key, only objects whose feet fall in a zone, people per zone."""
    cam = load_zones(ZONES_FILE).get(zones_key) if zones_key else None
    counts = {c: 0 for c in classes}
    zones: dict[str, int] = {}
    kept = []
    for label, conf, box in detector.detect(img):
        if label not in counts:
            continue
        z = None
        if cam:
            z = zone_of(((box[0] + box[2]) / 2, box[3]), cam, img.size)
            if z is None:
                continue
        counts[label] += 1
        if z and label == "personne":
            zones[z] = zones.get(z, 0) + 1
        kept.append((label, conf, box))
    return Result(counts, zones, kept)


def annotate(img: Image.Image, boxes: list[tuple[str, float, list[float]]], frames: bool = True) -> Image.Image:
    """Blur every detected person (privacy), then draw thin frames; return an image at display width."""
    out = img.convert("RGB").copy()
    for label, _, (x0, y0, x1, y1) in boxes:
        if label != "personne":
            continue
        pad = max(2, int(0.1 * (y1 - y0)))
        b = (max(0, int(x0) - pad), max(0, int(y0) - pad), min(out.width, int(x1) + pad), min(out.height, int(y1) + pad))
        if b[2] - b[0] < 2 or b[3] - b[1] < 2:
            continue
        region = out.crop(b)
        out.paste(region.filter(ImageFilter.GaussianBlur(max(2, (b[3] - b[1]) / 4))), b)
    if frames:
        draw = ImageDraw.Draw(out)
        w = max(2, out.width // 2000)
        for label, _, (x0, y0, x1, y1) in boxes:
            draw.rectangle((x0, y0, x1, y1), outline=(31, 49, 64) if label == "personne" else (75, 98, 115), width=w)
    if out.width > DISPLAY_WIDTH:
        out = out.resize((DISPLAY_WIDTH, round(out.height * DISPLAY_WIDTH / out.width)), Image.LANCZOS)
    return out
