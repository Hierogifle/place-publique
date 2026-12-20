"""The judgement of the two machine classes (dameuse, motoneige), on whole panoramas as the service sees them.

The training measures mAP on tiles. What matters to the station is different: on a whole image, is the machine
found, and how many boxes are false? Protocol, fixed on 19/12/2026 before any test result was seen:

- images: the webcam panoramas of flowview.engine_set, plus the panoramas of the person set (nearly all without any
  machine: that is where false alarms show). Every tile of the image is read, with or without a counting zone;
- passes: the service's tiles (640 px enlarged twice) cut every machine wider than the overlap allows, so a second
  pass with 1 600 px tiles reads the near machines. Both options (first pass alone, both) are compared;
- a machine is found when a box of its class covers it with IoU >= 0.5; every other box is a false alarm. One object
  cannot be a groomer and a snowmobile: of two overlapping boxes, the surer one is kept;
- a box on a grey zone of the annotations, or on a real machine without a box (ignored.json), counts for nothing.
  Every false alarm is looked at: a real machine found that way goes to ignored.json, never to the machines found,
  since the ones the model missed would stay unknown;
- thresholds: one per class, the best F1 on the validation images, in the middle of the equal ones. The test half is
  read once, with these thresholds;
- results are counts first (the test holds 23 groomers and 8 snowmobiles), by class, camera and width, the
  snowmobiles at the foot of SnowPark apart.

    python -m flowview.engine_eval val      # detect on validation, choose passes and thresholds
    python -m flowview.engine_eval test     # the judgement, once
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from flowview import engine_set as es
from flowview import evaluate as ev
from flowview import train_set as ts
from flowview.preannotate import cut_by_tile, iou, nms, tiles

WEIGHTS = "data/reference/baseline/train/engines/weights/best.pt"
CACHE = Path("data/reference/baseline/engine_eval")             # out of Git
CHOICE = es.ROOT / "thresholds.json"                            # passes and thresholds chosen on validation, in Git
LABELS = {i: name for name, i in es.IDS.items() if name != "personne"}
PASSES = {"640": (640, 1280), "1600": (1600, 1280)}             # tile in image pixels, size given to the model
OPTIONS = {"tuiles 640": ("640",), "tuiles 640 + 1600": ("640", "1600")}
FLOOR, OVERLAP, MATCH, BATCH = 0.05, 0.25, 0.5, 4
IGNORED = es.ROOT / "ignored.json"


def truth(part: str) -> dict[str, dict]:
    """Path of each image of a part -> its machines and the zones that count for nothing."""
    days, out = json.loads((es.ROOT / "split.json").read_text(encoding="utf-8")), {}
    for w in es.load():
        if days[es.camera_day(w["file"])[1]] == part:
            item = out.setdefault((es.WEBCAM / w["file"]).as_posix(), {"camera": es.camera_day(w["file"])[0], "boxes": [], "ignored": []})
            item["boxes"] += [b for b in w["boxes"] if b["label"] != "personne"]
            item["ignored"] += w["grey"]
    taken = {Path(f).name for f in out}
    machines = json.loads((es.ROOT / "person_images.json").read_text(encoding="utf-8"))
    for f in json.loads(ts.SPLIT.read_text(encoding="utf-8"))[part]:
        if f"{es.CAMERAS[f[:3]]}_{f.split('_')[1]}" not in taken:               # the same photo under its archive name
            out[(ev.IMAGES / f).as_posix()] = {"camera": es.CAMERAS[f[:3]], "boxes": machines.get(f, []), "ignored": []}
    for f, zones in json.loads(IGNORED.read_text(encoding="utf-8"))[part].items():
        next(item for path, item in out.items() if Path(path).name == f)["ignored"] += zones
    return out


def covered(box: list[float], zones: list[list[float]]) -> bool:
    """True if at least half of the box lies in one of the zones, or half of a zone in the box."""
    for z in zones:
        ix, iy = min(box[2], z[2]) - max(box[0], z[0]), min(box[3], z[3]) - max(box[1], z[1])
        if ix > 0 and iy > 0 and ix * iy >= 0.5 * min((box[2] - box[0]) * (box[3] - box[1]), (z[2] - z[0]) * (z[3] - z[1])):
            return True
    return False


def detect(part: str) -> dict[str, dict[str, list]]:
    """Raw machine boxes of every image and pass, before any merge; cached, so an interrupted run resumes."""
    from PIL import Image
    from ultralytics import YOLO

    Image.MAX_IMAGE_PIXELS = None                               # our own panoramas
    CACHE.mkdir(parents=True, exist_ok=True)
    path, files = CACHE / f"{part}.json", sorted(truth(part))
    done = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = [f for f in files if f not in done]
    model = YOLO(WEIGHTS) if todo else None
    for n, f in enumerate(todo, 1):
        img, found = Image.open(f).convert("RGB"), {}
        for name, (tile, imgsz) in PASSES.items():
            windows, found[name] = tiles(img.width, img.height, tile, OVERLAP), []
            for k in range(0, len(windows), BATCH):
                chunk = windows[k:k + BATCH]
                res = model.predict([img.crop(w) for w in chunk], imgsz=imgsz, conf=FLOOR, device=0, verbose=False,
                                    classes=sorted(LABELS))
                for w, r in zip(chunk, res, strict=True):
                    for b, c, s in zip(r.boxes.xyxy.tolist(), r.boxes.cls.int().tolist(), r.boxes.conf.tolist(), strict=True):
                        if not cut_by_tile(b, w, img.size):
                            found[name].append([LABELS[c], round(s, 3), [round(b[j] + w[j % 2], 1) for j in range(4)]])
        done[f] = found
        if n % 5 == 0 or n == len(todo):
            path.write_text(json.dumps(done), encoding="utf-8")
            print(f"{n}/{len(todo)}", flush=True)
    return {f: done[f] for f in files}


def merged(raw: dict[str, list], passes: tuple[str, ...]) -> list[tuple[str, float, list[float]]]:
    """One box per object: the passes put together, the surer box kept whatever its class."""
    dets = [{"cls": 0, "label": c, "conf": s, "box": b} for p in passes for c, s, b in raw[p]]
    return [(d["label"], d["conf"], d["box"]) for d in nms(dets, MATCH)]


def match(item: dict, found: list[tuple[str, float, list[float]]], label: str, conf: float) -> tuple[dict, list]:
    """Machines of one class found (position in item["boxes"] -> score) and the boxes that match none of them."""
    boxes, hit, false = item["boxes"], {}, []
    for c, s, b in sorted(found, key=lambda d: -d[1]):
        if c != label or s < conf:
            continue
        best = max((i for i, t in enumerate(boxes) if t["label"] == label and i not in hit),
                   key=lambda i: iou(boxes[i]["box"], b), default=None)
        if best is not None and iou(boxes[best]["box"], b) >= MATCH:
            hit[best] = s
        elif not covered(b, item["ignored"]):
            false.append((s, b))
    return hit, false


def score(gt: dict, dets: dict, label: str, conf: float) -> dict:
    """Counts of one class over a set of images."""
    total = found = false = 0
    images = set()
    for f, item in gt.items():
        hit, wrong = match(item, dets[f], label, conf)
        total += sum(b["label"] == label for b in item["boxes"])
        found += len(hit)
        false += len(wrong)
        images |= {f} if wrong else set()
    return {"engins": total, "trouvés": found, "fausses alertes": false, "images avec fausse alerte": len(images),
            "F1": round(2 * found / max(1, total + found + false), 3)}


def choose() -> dict:
    """Passes and thresholds on the validation images: best F1, in the middle of the equal thresholds."""
    gt, raw = truth("val"), detect("val")
    out = {"weights": WEIGHTS, "images": len(gt), "options": {}}
    for option, passes in OPTIONS.items():
        dets = {f: merged(r, passes) for f, r in raw.items()}
        best = {}
        for label in LABELS.values():
            f1 = {c / 100: score(gt, dets, label, c / 100)["F1"] for c in range(5, 96)}
            equal = [c for c, v in f1.items() if v == max(f1.values())]
            conf = equal[len(equal) // 2]
            best[label] = {"seuil": conf} | score(gt, dets, label, conf)
        out["options"][option] = best
    out["choix"] = max(OPTIONS, key=lambda o: sum(v["F1"] for v in out["options"][o].values()))
    CHOICE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def report(part: str) -> dict:
    """Result of a part at the chosen setting: every machine (found or not) and every false alarm, to look at."""
    choice = json.loads(CHOICE.read_text(encoding="utf-8"))
    best = choice["options"][choice["choix"]]
    gt, raw = truth(part), detect(part)
    dets = {f: merged(r, OPTIONS[choice["choix"]]) for f, r in raw.items()}
    out = {"images": len(gt), "choix": choice["choix"], "classes": {}, "engins": [], "fausses alertes": []}
    for label in LABELS.values():
        conf = best[label]["seuil"]
        out["classes"][label] = {"seuil": conf} | score(gt, dets, label, conf)
        for f, item in gt.items():
            hit, wrong = match(item, dets[f], label, conf)
            out["engins"] += [{"id": b["id"], "classe": label, "camera": item["camera"], "endroit": b.get("spot", ""),
                               "image": Path(f).name, "largeur": b["box"][2] - b["box"][0], "score": hit.get(i)}
                              for i, b in enumerate(item["boxes"]) if b["label"] == label]
            out["fausses alertes"] += [{"classe": label, "camera": item["camera"], "image": f, "score": s, "box": b}
                                       for s, b in wrong]
    (CACHE / f"{part}_report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    if argv not in (["val"], ["test"]):
        print(__doc__)
        return 1
    if argv == ["val"]:
        print(json.dumps(choose(), indent=1, ensure_ascii=False))
    res = report(argv[0])
    print(json.dumps(res["classes"], indent=1, ensure_ascii=False))
    for e in sorted(res["engins"], key=lambda e: (e["classe"], e["camera"], e["image"])):
        print(e["classe"], e["id"], e["endroit"], e["image"], f"{e['largeur']} px", e["score"] or "MANQUÉ")
    for e in sorted(res["fausses alertes"], key=lambda e: -e["score"]):
        print("fausse alerte", e["classe"], e["score"], e["image"], [round(v) for v in e["box"]])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
