"""Inference: image in, counts per class (and per zone) plus an annotated image at display width.

The detector runs by overlapping 640 px tiles enlarged to 1 280 px, only where a counting zone is (ADR 0041:
far-away skiers become twice as tall for the model). Thresholds come from configs/detector.json: one per camera
during opening hours, a higher one outside them. The annotated image is not blurred (ADR 0046: the station owns
its images and alone processes them); the service keeps it 24 hours.

The model is changed in configs/detector.json alone (restart the service after): `weights`, `tile`, `imgsz`, the
thresholds, `classes` (the model's class names -> the label shown; absent: the model's own names, as for a model
trained on our labels), `counted` (the labels counted and framed on every camera; absent: all of them) and `live`
(the livecams' settings). `personne` is the people count, the total, the class the livecams follow.

Machines (dameuse, motoneige) have their own settings, measured by flowview.engine_eval: `class_conf`, a threshold
per class, and `wide`, a second pass with larger tiles, since a near machine is cut by every 640 px tile. A class
with its own threshold is looked for in the whole image, not only where people are counted.

The `trained` block holds the settings of our own model (3 classes), which replace the others when its weights file is
there; without the file (a fresh clone, the public Docker image), the service runs on the original YOLO26s as before.
Our model no longer knows COCO's other classes: a camera that counts cars or animals has them from the original model
(`others`). The livecams keep the original model: ours was never measured on video.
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

ZONES_FILE = Path("configs/zones_lesarcs.json")
SETTINGS_FILE = Path("configs/detector.json")
DISPLAY_WIDTH = 2400
PEOPLE = "personne"


@dataclass
class Result:
    counts: dict[str, int]
    zones: dict[str, int]
    boxes: list[tuple[str, float, list[float]]] = field(default_factory=list)
    where: list[str | None] = field(default_factory=list)       # zone of each box, None without zones

    @property
    def total(self) -> int:
        return self.counts.get("personne", 0)


def settings(path: Path = SETTINGS_FILE, trained: bool = True) -> dict:
    """The settings in use: those of the `trained` block over the others when its weights are on this machine."""
    cfg = json.loads(path.read_text(encoding="utf-8"))
    own = cfg.pop("trained", None)
    return cfg | own if trained and own and Path(own["weights"]).exists() else cfg


def class_map(names: dict[int, str], cfg: dict | None = None) -> dict[int, str]:
    """The model's class ids we keep -> the label shown, from the model's own names (model.names) and the `classes`
    setting. Without that setting, every class keeps its own name (a model trained on our labels)."""
    cfg = settings() if cfg is None else cfg
    rename = cfg.get("classes")
    if rename is None:
        return dict(names)
    return {i: rename[n] for i, n in names.items() if n in rename}


def counted(cfg: dict | None = None) -> list[str]:
    """The labels counted and framed on every camera (setting `counted`; absent: every label of `classes`)."""
    cfg = settings() if cfg is None else cfg
    labels = cfg.get("counted") or list(dict.fromkeys((cfg.get("classes") or {PEOPLE: PEOPLE}).values()))
    return [PEOPLE, *[c for c in labels if c != PEOPLE]]


def _labels(cfg: dict) -> list[str]:
    return list(dict.fromkeys([PEOPLE, *(cfg.get("classes") or {}).values(), *counted(cfg),
                               *cfg.get("others", {}).get("classes", {}).values()]))


CLASSES = _labels(settings())          # the labels a camera may count (camera form, /api/infer)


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
                 conf: float | None = None, zones_only: bool | None = None, device: str | None = None,
                 live: bool = False, cfg: dict | None = None):
        """live: the livecams' detector, with the settings of `live` in configs/detector.json over the others."""
        if live:
            cfg = settings(trained=False)
            cfg = cfg | cfg.get("live", {})
        cfg = cfg or settings()
        self.cfg = cfg
        self.weights = weights or cfg["weights"]
        self.imgsz = imgsz or cfg["imgsz"]
        self.tile = tile if tile is not None else cfg["tile"]
        # boxes are kept down to the lowest threshold in use; count() applies the camera's own threshold
        self.conf = conf if conf is not None else min([*cfg["conf"].values(), cfg["conf_off_hours"],
                                                       *cfg.get("class_conf", {}).values()])
        self.zones_only = cfg["zones_only"] if zones_only is None else zones_only
        self.device = device
        self._model = None
        self.ids: dict[int, str] = {}                  # the model's class ids kept -> label
        self._lock = threading.Lock()
        self._others: Detector | None = None

    def others(self, img: Image.Image, camera: dict | None, labels: list[str]) -> list[tuple[str, float, list[float]]]:
        """Boxes of the labels only the original model knows (setting `others`), loaded the first time it is needed."""
        cfg = self.cfg.get("others", {})
        want = [c for c in labels if c in cfg.get("classes", {}).values()]
        if not want:
            return []
        with self._lock:
            if self._others is None:
                self._others = Detector(device=self.device, cfg=settings(trained=False))
        return [d for d in self._others.detect(img, camera) if d[0] in want]

    def _load(self):
        if self._model is None:
            from ultralytics import YOLO
            model = YOLO(self.weights)
            self.ids = class_map(model.names, self.cfg)
            if PEOPLE not in self.ids.values():
                raise ValueError(f"{self.weights}: no class gives '{PEOPLE}' (setting `classes` of {SETTINGS_FILE})")
            self._model = model
        return self._model

    @property
    def labels(self) -> list[str]:
        """The labels this model gives, people first."""
        with self._lock:
            self._load()
        return list(dict.fromkeys([PEOPLE, *self.ids.values()]))

    def detect(self, img: Image.Image, camera: dict | None = None) -> list[tuple[str, float, list[float]]]:
        """Boxes of the classes the settings keep (`classes`); with a camera and zones_only, people are looked for only
        in the tiles that overlap a zone, machines (`class_conf`) in the whole image, with the `wide` pass too."""
        with self._lock:
            model = self._load()
            machines = {i for i, label in self.ids.items() if label in self.cfg.get("class_conf", {})}
            dets, wide = [], self.cfg.get("wide")
            bounds = zone_bounds(camera, img.size, margin=True) if camera and self.zones_only else None
            for size, imgsz, ids in [(self.tile, self.imgsz, set(self.ids)),
                                     *([(wide["tile"], wide["imgsz"], machines)] if wide and machines else [])]:
                windows = [(0, 0, img.width, img.height)] if not size or max(img.size) <= size \
                    else tiles(img.width, img.height, size, 0.25)
                for w in windows:
                    off_zone = bounds is not None and len(windows) > 1 and not touches(w, bounds)
                    want = ids & machines if off_zone else ids
                    if not want:
                        continue
                    r = model.predict(img.crop(w), imgsz=imgsz, conf=self.conf, device=self.device,
                                      classes=sorted(want), verbose=False)[0]
                    for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                        if len(windows) > 1 and cut_by_tile(b, w, img.size):
                            continue
                        # an object is one machine or the other: they share a group, the surer box is kept
                        dets.append({"cls": "machine" if int(k) in machines else int(k), "id": int(k), "conf": float(c),
                                     "box": [b[0] + w[0], b[1] + w[1], b[2] + w[0], b[3] + w[1]]})
        kept = []
        for group in dict.fromkeys(d["cls"] for d in dets):
            kept += nms([d | {"cls": 0} for d in dets if d["cls"] == group],
                        0.5 if group == "machine" else self.cfg.get("nms_iou", 0.5))
        return [(self.ids[d["id"]], d["conf"], d["box"]) for d in sorted(kept, key=lambda d: -d["conf"])]

    def objects(self, frame, labels: list[str] | None = None) -> list[tuple[str, float, list[float]]]:
        """(label, confidence, box) of the chosen labels (default: people) in one video frame (BGR array, as OpenCV
        reads it), whole frame, half precision on a GPU.

        The live path: no tiles, no conversion to a picture first (19 ms saved per 1080p frame), 16-bit maths
        (40 -> 32 ms per 1920 px frame on the RTX 5060, measured 17/12/2026)."""
        with self._lock:
            model = self._load()
            want = set(labels or [PEOPLE])
            ids = sorted(i for i, label in self.ids.items() if label in want)
            quick = {"quantize": 16} if str(getattr(model, "device", "cpu")).startswith("cuda") else {}
            r = model.predict(frame, imgsz=self.imgsz, conf=self.conf, device=self.device, classes=ids, verbose=False,
                              **quick)[0]
            own = self.cfg.get("class_conf", {})
            return [(self.ids[int(k)], float(c), b)
                    for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())
                    if c >= own.get(self.ids[int(k)], 0)]

    def people(self, frame) -> list[tuple[float, list[float]]]:
        """(confidence, box) of the people in one video frame."""
        return [(c, b) for _, c, b in self.objects(frame)]


def uncalibrated_rule(zones_key: str | None, cfg: dict | None = None):
    """For a camera with neither zones nor a tuned threshold: the confidence a box of a given height (pixels of the
    full image) needs, small ones more (ADR 0058). Far rocks, lone trees and piste poles come out as small, unsure
    people on the wide views of the summits. None for a calibrated camera."""
    cfg = cfg or settings()
    rule = cfg.get("uncalibrated")
    if not rule or (zones_key and zones_key in cfg["conf"]):
        return None
    return lambda height: rule["small_conf"] if height < rule["small_px"] else rule["conf"]


def count(img: Image.Image, detector, classes: list[str], zones_key: str | None = None,
          conf: float | None = None) -> Result:
    """Count the chosen classes; with a zones key, only objects whose feet fall in a counted zone or its margin
    (ADR 0042), people per zone.

    conf: threshold to apply (default: the camera's opening-hours threshold of configs/detector.json)."""
    cam = load_zones(ZONES_FILE).get(zones_key) if zones_key else None
    cam = without_removed(cam) if cam else None          # removed zones are not counted (ADR 0042)
    conf = threshold(zones_key) if conf is None else conf
    need, own = uncalibrated_rule(zones_key), settings().get("class_conf", {})
    counts = {c: 0 for c in classes}
    zones: dict[str, int] = {}
    kept, where = [], []
    found = detector.detect(img, cam) + (detector.others(img, cam, classes) if hasattr(detector, "others") else [])
    for label, score, box in found:
        if label not in counts or score < own.get(label, conf) or \
                (need and label not in own and score < need(box[3] - box[1])):
            continue
        z = None
        if cam and label not in own:                     # a machine matters wherever it is in the image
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
    that the page draws them over the image at any zoom (they can be shown or hidden); a box of another class than
    people has its label after the zone."""
    w, h = size
    return [[round(b[0] / w, 4), round(b[1] / h, 4), round(b[2] / w, 4), round(b[3] / h, 4), round(c, 2), z]
            + ([] if label == PEOPLE else [label])
            for (label, c, b), z in zip(res.boxes, res.where or [None] * len(res.boxes))]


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
