"""Inference: image in, counts per class (and per zone) plus an annotated image at display width.

The detector runs by overlapping 640 px tiles enlarged to 1 280 px, only where a counting zone is (ADR 0041:
far-away skiers become twice as tall for the model). Thresholds come from configs/detector.json: one per camera
during opening hours, a higher one outside them. The annotated image is not blurred (ADR 0046: the station owns
its images and alone processes them); the service keeps it 24 hours.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from flowview.preannotate import cut_by_tile, nms, tiles
from flowview.zones import load_zones, touches, without_removed, zone_bounds, zone_of

COCO = {0: "personne", 2: "voiture", 7: "camion", 5: "bus", 15: "animal", 16: "animal", 17: "animal"}
CLASSES = ["personne", "voiture", "camion", "bus", "animal"]
ZONES_FILE = Path("configs/zones_lesarcs.json")
SETTINGS_FILE = Path("configs/detector.json")
DISPLAY_WIDTH = 2400


@dataclass
class Result:
    counts: dict[str, int]
    zones: dict[str, int]
    boxes: list[tuple[str, float, list[float]]] = field(default_factory=list)
    where: list[str | None] = field(default_factory=list)       # zone of each box, None without zones

    @property
    def total(self) -> int:
        return self.counts.get("personne", 0)


def settings(path: Path = SETTINGS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def threshold(zones_key: str | None, when: datetime | None = None, cfg: dict | None = None) -> float:
    """Confidence threshold for a camera at a local time (None: opening hours)."""
    cfg = cfg or settings()
    if when is not None:
        start, end = (time.fromisoformat(t) for t in cfg["operating_hours"])
        if not start <= when.time() < end:
            return cfg["conf_off_hours"]
    return cfg["conf"].get(zones_key or "", cfg["conf"]["default"])


class Detector:
    def __init__(self, weights: str | None = None, imgsz: int | None = None, tile: int | None = None,
                 conf: float | None = None, zones_only: bool | None = None, device: str | None = None):
        cfg = settings()
        self.weights = weights or cfg["weights"]
        self.imgsz = imgsz or cfg["imgsz"]
        self.tile = tile if tile is not None else cfg["tile"]
        # boxes are kept down to the lowest threshold in use; count() applies the camera's own threshold
        self.conf = conf if conf is not None else min([*cfg["conf"].values(), cfg["conf_off_hours"]])
        self.zones_only = cfg["zones_only"] if zones_only is None else zones_only
        self.device = device
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            from ultralytics import YOLO
            self._model = YOLO(self.weights)
        return self._model

    def detect(self, img: Image.Image, camera: dict | None = None) -> list[tuple[str, float, list[float]]]:
        """Boxes of the COCO classes we count; with a camera and zones_only, only tiles that overlap a zone."""
        with self._lock:
            model = self._load()
            windows = [(0, 0, img.width, img.height)] if not self.tile or max(img.size) <= self.tile \
                else tiles(img.width, img.height, self.tile, 0.25)
            if camera and self.zones_only and len(windows) > 1:
                bounds = zone_bounds(camera, img.size, margin=True)
                windows = [w for w in windows if touches(w, bounds)]
            dets = []
            for x0, y0, x1, y1 in windows:
                r = model.predict(img.crop((x0, y0, x1, y1)), imgsz=self.imgsz, conf=self.conf, device=self.device,
                                  classes=sorted(COCO), verbose=False)[0]
                for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                    if len(windows) > 1 and cut_by_tile(b, (x0, y0, x1, y1), img.size):
                        continue
                    dets.append({"cls": int(k), "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        return [(COCO[d["cls"]], d["conf"], d["box"]) for d in nms(dets)]


def count(img: Image.Image, detector, classes: list[str], zones_key: str | None = None,
          conf: float | None = None) -> Result:
    """Count the chosen classes; with a zones key, only objects whose feet fall in a counted zone or its margin
    (ADR 0042), people per zone.

    conf: threshold to apply (default: the camera's opening-hours threshold of configs/detector.json)."""
    cam = load_zones(ZONES_FILE).get(zones_key) if zones_key else None
    cam = without_removed(cam) if cam else None          # removed zones are not counted (ADR 0042)
    conf = threshold(zones_key) if conf is None else conf
    counts = {c: 0 for c in classes}
    zones: dict[str, int] = {}
    kept, where = [], []
    for label, score, box in detector.detect(img, cam):
        if label not in counts or score < conf:
            continue
        z = None
        if cam:
            z = zone_of(((box[0] + box[2]) / 2, box[3]), cam, img.size, margin=True)
            if z is None:
                continue
        counts[label] += 1
        if z and label == "personne":
            zones[z] = zones.get(z, 0) + 1
        kept.append((label, score, box))
        where.append(z)
    return Result(counts, zones, kept, where)


def box_list(res: Result, size: tuple[int, int]) -> list[list]:
    """The counted boxes as stored with a measure: [x0, y0, x1, y1, confidence, zone], in fractions of the image, so
    that the page draws them over the image at any zoom (they can be shown or hidden)."""
    w, h = size
    return [[round(b[0] / w, 4), round(b[1] / h, 4), round(b[2] / w, 4), round(b[3] / h, 4), round(c, 2), z]
            for (label, c, b), z in zip(res.boxes, res.where or [None] * len(res.boxes)) if label == "personne"]


def annotate(img: Image.Image, boxes: list[tuple[str, float, list[float]]], frames: bool = True,
             blur: bool = False) -> Image.Image:
    """Draw thin frames on the counted objects and return an image at display width.

    No blur by default (ADR 0046): the images belong to the station, which alone processes them, and its operators
    must see what the model saw. blur=True blurs every counted person, for a showing outside the station."""
    out = img.convert("RGB").copy()
    for label, _, (x0, y0, x1, y1) in boxes if blur else []:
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
