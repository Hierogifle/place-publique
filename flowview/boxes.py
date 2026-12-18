"""Step 1 of notebook 04: one box per person already pointed in the reference set (240 images with ground truth).

The ground truth is made of points, checked by Romuald (ADR 0033 to 0037). A box is needed for detection metrics
(IoU, mAP) and for training. Rule: **one box per point, never more, never fewer**, so that the number of boxes per
image and per zone falls back on the point counts of data/reference/ground_truth.csv.

Where each box comes from:
- session B (216 images): every point was born from a YOLO26x detection, reviewed by eye (ADR 0036), and kept that
  box: pass 1 (tiles of 1 280 px) or pass 2 (tiles of 640 px enlarged twice);
- session A (24 images): points were clicked in the middle of the body in CVAT (ADR 0033). Each point is matched one
  to one (Hungarian method) to a box that contains it: first the YOLO26x pre-annotation it was corrected from
  (tiles of 1 280 px), then a new YOLO26x pass (tiles of 640 px enlarged twice, flowview.detect_raw). A point that
  no box contains gets a box estimated from its neighbours, marked `estimated`, and is checked by eye.

Disputed cases are listed for a check by eye (planches out of Git): points without a model box, model boxes without a
point (a confident YOLO26x box in an annotated zone that no point explains), and session B boxes that the new pass
draws very differently. Nothing here adds or removes a person: that stays Romuald's call.

    python -m flowview.boxes build      # data/reference/boxes/boxes.json, COCO and YOLO exports, count check
    python -m flowview.boxes sheets     # review sheets of the disputed cases and the random sample (out of Git)
"""
from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from flowview import detect_raw as dr
from flowview import evaluate as ev
from flowview.reference import ground_truth as gtb
from flowview.stats import iou_matrix
from flowview.zones import annotated_camera, load_zones, zone_of

OUT = Path("data/reference/boxes")
SHEETS = OUT / "planches"                     # crops of webcam images: out of Git (data/reference/boxes/.gitignore)
MASTER = OUT / "boxes.json"
REVIEW = OUT / "review.json"                  # verdicts given by eye on the disputed cases (coordinates only)
X640 = dr.key("models/yolo26x.pt", 640, 1280, 0.25, False)
X1280_A = Path("data/reference/sessions/A_pistes_preannotation_v2.json")
# label -> class id. Order is the YOLO/COCO id; new classes are appended, never inserted (ids stay stable).
CLASSES = ["personne", "animal"]
TRAIN_CLASSES = ["personne"]                  # classes exported for training (animal: 7 boxes, too few)
SEED = 20261218


def manifest() -> dict[str, dict]:
    with open("data/reference/manifest.csv", encoding="utf-8") as fh:
        return {r["file"]: r for r in csv.DictReader(fh)}


def camera_for(f: str, session: str, cams: dict) -> dict:
    """Zones of the camera as counted in the ground truth: session B on the parts visible while annotating."""
    cam = cams[ev.CAMERA[f[:3]]]
    return annotated_camera(cam) if session == "B" else cam


def x640_boxes(conf: float = ev.CACHE_CONF) -> dict[str, list[list[float]]]:
    """The new YOLO26x pass (tiles of 640 px enlarged twice), duplicates between tiles merged as the service does."""
    return dr.merged(dr.load(X640), conf, 0.5)


def contains(box, x: float, y: float, pad: float = 0.15) -> bool:
    w, h = box[2] - box[0], box[3] - box[1]
    return box[0] - pad * w <= x <= box[2] + pad * w and box[1] - pad * h <= y <= box[3] + pad * h


def assign(points: list[dict], boxes: list[list[float]]) -> dict[int, int]:
    """One-to-one point -> box: a pair is allowed when the box (padded by 15 %) contains the point; among allowed
    pairs, the assignment that keeps the most pairs, then puts each point closest to its box centre (in box heights)."""
    from scipy.optimize import linear_sum_assignment

    if not points or not boxes:
        return {}
    big = 1e6
    cost = np.full((len(points), len(boxes)), big)
    for i, p in enumerate(points):
        for j, b in enumerate(boxes):
            if contains(b, p["x"], p["y"]):
                h = max(1.0, b[3] - b[1])
                cost[i, j] = np.hypot((b[0] + b[2]) / 2 - p["x"], (b[1] + b[3]) / 2 - p["y"]) / h
    rows, cols = linear_sum_assignment(cost)
    return {int(i): int(j) for i, j in zip(rows, cols) if cost[i, j] < big}


def estimate(p: dict, matched: list[dict]) -> list[float]:
    """Box for a point no detection contains: height and width of the 5 nearest boxed people of the same image."""
    if not matched:
        h, w = 20.0, 8.0
    else:
        near = sorted(matched, key=lambda q: (q["x"] - p["x"]) ** 2 + (q["y"] - p["y"]) ** 2)[:5]
        h = float(np.median([q["box"][3] - q["box"][1] for q in near]))
        w = float(np.median([q["box"][2] - q["box"][0] for q in near]))
    return [p["x"] - w / 2, p["y"] - h / 2, p["x"] + w / 2, p["y"] + h / 2]


def session_a_boxes(x640: dict[str, list]) -> dict[str, list[dict]]:
    """Session A points with a box each: pre-annotation box, else new pass box, else estimated."""
    pts = gtb.session_a()
    job = json.loads((gtb.SESS / "A_pistes_job4_apres_correction.json").read_text(encoding="utf-8"))
    files = sorted(pts)
    raw: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for s in job["shapes"]:                               # same order as gtb.session_a(): the clicked positions
        raw[files[s["frame"]]].append(tuple(s["points"][:2]))
    pre = json.loads(X1280_A.read_text(encoding="utf-8"))["images"]
    out = {}
    for f in files:
        people = [p | {"x": x, "y": y} for p, (x, y) in zip(pts[f], raw[f])]
        stage1 = [q["box"] for q in pre.get(f, [])]
        a1 = assign(people, stage1)
        for i, j in a1.items():
            people[i] |= {"box": stage1[j], "box_source": "x1280"}
        # second pass: boxes that do not repeat a box already used
        used = np.array([stage1[j] for j in a1.values()], float).reshape(-1, 4)
        cand = [b[:4] for b in x640.get(f, [])]
        if len(used) and cand:
            cand = [b for b, m in zip(cand, iou_matrix(np.array(cand), used).max(1)) if m < 0.5]
        rest = [i for i in range(len(people)) if "box" not in people[i]]
        a2 = assign([people[i] for i in rest], cand)
        for k, j in a2.items():
            people[rest[k]] |= {"box": cand[j], "box_source": "x640"}
        boxed = [p for p in people if "box" in p]
        for p in people:
            if "box" not in p:
                p |= {"box": estimate(p, boxed), "box_source": "estimated"}
        out[f] = people
    return out


def build() -> dict:
    """boxes.json: per image, every pointed person (and animal) with its box, zone and origin."""
    cams = load_zones(ev.ZONES)
    meta = manifest()
    x640 = x640_boxes()
    a = session_a_boxes(x640)
    b = gtb.session_b()
    images = {}
    for session, src in (("A", a), ("B", b)):
        for f, pts in sorted(src.items()):
            m = meta[f]
            size = (int(m["width"]), int(m["height"]))
            cam = camera_for(f, session, cams)
            items = []
            for k, p in enumerate(pts):
                box = [round(float(v), 1) for v in p["box"]]
                fx, fy = p["foot_x"], p["foot_y"]
                item = {"id": k, "label": p["label"], "box": box, "point": [round(p["x"], 1), round(p["y"], 1)],
                        "incertain": bool(p["incertain"]),
                        # zone as in ground_truth.csv (feet of the point), and zone of the box's own feet
                        "zone": zone_of((fx, fy), cam, size) or "hors",
                        "zone_box": zone_of(((box[0] + box[2]) / 2, min(box[3], size[1] - 1)), cam, size) or "hors",
                        "box_source": p.get("box_source") or {"pass1": "x1280", "pass2": "x640"}[p["src"]]}
                items.append(item)
            images[f] = {"session": session, "camera": m["camera"], "width": size[0], "height": size[1],
                         "moment": m["moment"], "crowd_level": m["crowd_level"], "boxes": items}
    data = {"images": images}
    for d in b_disagreements(data):
        it = images[d["file"]]["boxes"][d["id"]]
        if partial_box(it, d["x640"], images[d["file"]]["boxes"]):
            it |= {"box": d["x640"], "box_source": "x640 (rectangle partiel remplacé)", "box_before": it["box"]}
    review = json.loads(REVIEW.read_text(encoding="utf-8")) if REVIEW.exists() else {}
    for key, verdict in review.get("box_fix", {}).items():          # boxes redrawn by eye: "file#id" -> box
        f, k = key.split("#")
        images[f]["boxes"][int(k)] |= {"box": verdict["box"], "box_source": "hand"}
    data = {"note": "One box per ground-truth point (ADR 0033 to 0037). Coordinates in pixels of the full panorama, "
                    "x0 y0 x1 y1. zone: zone of the point's feet, as in ground_truth.csv; zone_box: zone of the box's "
                    "bottom centre. box_source: x1280 / x640 = YOLO26x by tiles of 1 280 px / 640 px enlarged twice, "
                    "estimated = from the neighbours, hand = redrawn by eye.",
            "classes": CLASSES, "images": images}
    OUT.mkdir(parents=True, exist_ok=True)
    MASTER.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    return data


def load() -> dict:
    return json.loads(MASTER.read_text(encoding="utf-8"))


def count_check(data: dict) -> tuple[list[dict], list[dict]]:
    """Boxes per image and zone against ground_truth.csv, by the point's zone and by the box's own feet."""
    with open(ev.GT, encoding="utf-8") as fh:
        truth = {(r["file"], r["zone"]): int(r["personne"]) for r in csv.DictReader(fh)}
    rows, moved = [], []
    for f, im in data["images"].items():
        by_point, by_box = Counter(), Counter()
        for it in im["boxes"]:
            if it["label"] != "personne":
                continue
            by_point[it["zone"]] += 1
            by_box[it["zone_box"]] += 1
            if it["zone"] != it["zone_box"]:
                moved.append({"file": f, "id": it["id"], "zone point": it["zone"], "zone rectangle": it["zone_box"],
                              "origine": it["box_source"]})
        for (ff, z), n in truth.items():
            if ff == f:
                rows.append({"file": f, "zone": z, "points": n, "rectangles": by_point[z], "rectangles (pieds)": by_box[z]})
    return rows, moved


def unexplained_boxes(data: dict, conf: float = 0.4) -> list[dict]:
    """Confident new-pass boxes whose feet fall in an annotated zone, that no point explains: possible people the
    ground truth missed, or false detections. Overlap below 0.3 with every true box and no point inside."""
    x640 = x640_boxes(conf)
    cams = load_zones(ev.ZONES)
    out = []
    for f, im in data["images"].items():
        cam = camera_for(f, im["session"], cams)
        size = (im["width"], im["height"])
        truth = np.array([it["box"] for it in im["boxes"]], float).reshape(-1, 4)
        for b in x640.get(f, []):
            z = zone_of(((b[0] + b[2]) / 2, min(b[3], size[1] - 1)), cam, size)
            if not z:
                continue
            best = iou_matrix(np.array([b[:4]]), truth).max() if len(truth) else 0.0
            inside = any(contains(b, *it["point"], pad=0) for it in im["boxes"])
            if best < 0.3 and not inside:
                out.append({"file": f, "zone": z, "box": [round(v, 1) for v in b[:4]], "conf": b[4],
                            "h": round(b[3] - b[1], 1), "iou max": round(float(best), 2)})
    return out


def partial_box(it: dict, alt: list[float], items: list[dict]) -> bool:
    """A session B box that covers only part of a person (legs, head): the new box holds at least 80 % of it,
    no other pointed person, and is at most 3 times as tall."""
    b = it["box"]
    ix = max(0.0, min(b[2], alt[2]) - max(b[0], alt[0]))
    iy = max(0.0, min(b[3], alt[3]) - max(b[1], alt[1]))
    area = (b[2] - b[0]) * (b[3] - b[1])
    others = any(contains(alt, *o["point"], pad=0) for o in items if o is not it)
    return area > 0 and ix * iy / area >= 0.8 and not others and (alt[3] - alt[1]) <= 3 * (b[3] - b[1])


def b_disagreements(data: dict, thr: float = 0.3) -> list[dict]:
    """Session B boxes that a confident new-pass box covers the point of, but with an IoU below thr."""
    x640 = x640_boxes(0.25)
    out = []
    for f, im in data["images"].items():
        if im["session"] != "B":
            continue
        dets = np.array([b[:4] for b in x640.get(f, [])], float).reshape(-1, 4)
        if not len(dets):
            continue
        boxes = np.array([it["box"] for it in im["boxes"]], float)
        iou = iou_matrix(boxes, dets)
        for k, it in enumerate(im["boxes"]):
            cover = [j for j in range(len(dets)) if contains(dets[j], *it["point"], pad=0)]
            if cover and iou[k, cover].max() < thr:
                j = max(cover, key=lambda j: iou[k, j])
                out.append({"file": f, "id": it["id"], "box": it["box"], "x640": [round(v, 1) for v in dets[j]],
                            "iou": round(float(iou[k, j]), 2), "origine": it["box_source"]})
    return out


# ---------------------------------------------------------------- what the review by eye found


def review() -> dict:
    return json.loads(REVIEW.read_text(encoding="utf-8")) if REVIEW.exists() else {}


def proposed_additions(data: dict) -> list[dict]:
    """People without a point that the review saw as real (verdict P), with the zone of their feet.

    Not part of the ground truth (Romuald decides); used for the sensitivity check and as training labels."""
    cams = load_zones(ev.ZONES)
    rv = review()
    out = []
    for kind in ("rectangle_sans_point", "rectangle_sans_point_bas"):
        for v in rv.get(kind, []):
            if v["verdict"] != "P":
                continue
            im = data["images"][v["file"]]
            cam, size = camera_for(v["file"], im["session"], cams), (im["width"], im["height"])
            b = v["box"]
            out.append({"file": v["file"], "label": "personne", "box": b, "incertain": False,
                        "zone": zone_of(((b[0] + b[2]) / 2, min(b[3], size[1] - 1)), cam, size) or "hors",
                        "box_source": "ajout proposé (revue)", "conf": v["conf"], "kind": kind})
    return out


def unsure_regions(data: dict) -> dict[str, list[list[float]]]:
    """Boxes nobody can label: doubtful verdicts, and the 0.4 to 0.6 candidates left unseen (about 3 in 4 are real
    people). Training greys them out, so the model learns them neither as people nor as background."""
    rv = review()
    seen = {(v["file"], tuple(v["box"])) for v in rv.get("rectangle_sans_point_bas", [])}
    out: dict[str, list] = defaultdict(list)
    for kind in ("rectangle_sans_point", "rectangle_sans_point_bas"):
        for v in rv.get(kind, []):
            if v["verdict"] == "?":
                out[v["file"]].append(v["box"])
    for c in unexplained_boxes(data):
        if 0.4 <= c["conf"] < 0.6 and (c["file"], tuple(c["box"])) not in seen:
            out[c["file"]].append(c["box"])
    return dict(out)


# ---------------------------------------------------------------- review sheets (images, out of Git)


def sheet(items: list[dict], path: Path, cols: int = 8, cell: int = 200, context: float = 4.0, start: int = 0,
          data: dict | None = None) -> None:
    """Crops around each item, numbered: `box` in red, `alt` (another candidate box) in yellow, `point` in cyan,
    and (if data is given) the ground-truth boxes of the image in green.

    Each crop is a square of context x the box height (at least 48 px) around the box centre, scaled to cell px."""
    from PIL import Image, ImageDraw

    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", (cols * cell, rows * (cell + 16)), (30, 30, 30))
    draw = ImageDraw.Draw(out)
    by_file = defaultdict(list)
    for n, it in enumerate(items):
        by_file[it["file"]].append((n, it))
    for f, its in by_file.items():
        img = Image.open(ev.IMAGES / f).convert("RGB")
        for n, it in its:
            b = it["box"]
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            side = max(48.0, context * (b[3] - b[1]), 1.6 * (b[2] - b[0]))
            x0, y0 = cx - side / 2, cy - side / 2
            crop = img.crop((int(x0), int(y0), int(x0 + side), int(y0 + side))).resize((cell, cell), Image.NEAREST)
            d = ImageDraw.Draw(crop)
            k = cell / int(side)
            tr = lambda bb, x0=int(x0), y0=int(y0), k=k: [(bb[0] - x0) * k, (bb[1] - y0) * k, (bb[2] - x0) * k, (bb[3] - y0) * k]
            if data is not None:
                for g in data["images"][f]["boxes"]:
                    gb = g["box"]
                    if gb[2] > x0 and gb[0] < x0 + side and gb[3] > y0 and gb[1] < y0 + side and gb != b:
                        d.rectangle(tr(gb), outline=(60, 220, 90), width=1)
            if it.get("alt"):
                d.rectangle(tr(it["alt"]), outline=(255, 220, 0), width=1)
            d.rectangle(tr(b), outline=(255, 40, 40), width=2)
            if it.get("point"):
                px, py = (it["point"][0] - int(x0)) * k, (it["point"][1] - int(y0)) * k
                d.ellipse([px - 3, py - 3, px + 3, py + 3], outline=(0, 255, 255), width=2)
            r, c = divmod(n, cols)
            out.paste(crop, (c * cell, r * (cell + 16) + 16))
            draw.text((c * cell + 3, r * (cell + 16) + 2), f"{start + n} {it.get('tag', '')}", fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path, quality=88)


# ---------------------------------------------------------------- exports


def yolo_line(cls: int, box, w: int, h: int) -> str:
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    return f"{cls} {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}"


def export(data: dict) -> None:
    """YOLO (one txt per panorama, normalised centre and size) and COCO (one json), every class of CLASSES."""
    ydir = OUT / "yolo" / "labels"
    ydir.mkdir(parents=True, exist_ok=True)
    coco = {"info": {"description": "FlowView reference set, boxes from ground-truth points (no image included)",
                     "version": "1.0", "date_created": "2026-12-18"},
            "categories": [{"id": i + 1, "name": c, "supercategory": "objet"} for i, c in enumerate(CLASSES)],
            "images": [], "annotations": []}
    ann = 0
    for n, (f, im) in enumerate(sorted(data["images"].items()), 1):
        w, h = im["width"], im["height"]
        lines = [yolo_line(CLASSES.index(it["label"]), it["box"], w, h) for it in im["boxes"]]
        (ydir / f"{Path(f).stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        coco["images"].append({"id": n, "file_name": f, "width": w, "height": h, "camera": im["camera"],
                               "session": im["session"], "moment": im["moment"]})
        for it in im["boxes"]:
            ann += 1
            x0, y0, x1, y1 = it["box"]
            coco["annotations"].append({"id": ann, "image_id": n, "category_id": CLASSES.index(it["label"]) + 1,
                                        "bbox": [x0, y0, round(x1 - x0, 1), round(y1 - y0, 1)],
                                        "area": round((x1 - x0) * (y1 - y0), 1), "iscrowd": 0,
                                        "attributes": {"incertain": it["incertain"], "zone": it["zone"],
                                                       "box_source": it["box_source"]}})
    (OUT / "coco.json").write_text(json.dumps(coco, ensure_ascii=False), encoding="utf-8")
    (OUT / "yolo" / "classes.txt").write_text("\n".join(CLASSES) + "\n", encoding="utf-8")


def sample(data: dict, n_images: int = 6, per_image: int = 20) -> list[dict]:
    """Random sample for Romuald's check by eye: n_images day images (2 per camera), per_image boxes each."""
    rng = random.Random(SEED)
    out = []
    for cam in ("ARC", "GRZ", "MTB"):
        files = sorted(f for f, im in data["images"].items() if f.startswith(cam) and im["moment"] in ev.OPERATING
                       and len(im["boxes"]) >= per_image)
        for f in rng.sample(files, 2):
            ids = rng.sample(range(len(data["images"][f]["boxes"])), per_image)
            out += [{"file": f, "id": k} for k in sorted(ids)]
    return out


def cases(data: dict) -> dict[str, list[dict]]:
    """The disputed cases to look at, and the random sample for Romuald, ready for sheet()."""
    rng = random.Random(SEED)
    out = {}
    out["point_sans_rectangle"] = [{"file": f, "id": it["id"], "box": it["box"], "point": it["point"], "tag": f[:3]}
                                   for f, im in data["images"].items() for it in im["boxes"]
                                   if it["box_source"] == "estimated"]
    un = sorted(unexplained_boxes(data), key=lambda u: -u["conf"])
    # every case from 0.6 is looked at; below, a random sample of 96 measures the share of real people (ADR 0036)
    out["rectangle_sans_point"] = [u | {"tag": f"{u['conf']:.2f}"} for u in un if u["conf"] >= 0.6]
    low = [u | {"tag": f"{u['conf']:.2f}"} for u in un if u["conf"] < 0.6]
    out["rectangle_sans_point_bas"] = sorted(rng.sample(low, min(96, len(low))), key=lambda u: -u["conf"])
    out["rectangle_sans_point_bas_total"] = [{"n": len(low)}]
    dis = b_disagreements(data)
    out["rectangle_different"] = [{"file": d["file"], "id": d["id"], "box": d["box"], "alt": d["x640"],
                                   "tag": f"{d['iou']:.2f}"} for d in dis]
    out["echantillon"] = [{"file": c["file"], "id": c["id"], "box": data["images"][c["file"]]["boxes"][c["id"]]["box"],
                           "point": data["images"][c["file"]]["boxes"][c["id"]]["point"],
                           "tag": data["images"][c["file"]]["boxes"][c["id"]]["box_source"]} for c in sample(data)]
    return out


def write_sheets(data: dict, per_sheet: int = 48) -> dict[str, int]:
    """One or more numbered sheets per kind of case, and the list behind them (cases.json, coordinates only)."""
    cs = cases(data)
    (OUT / "cases.json").write_text(json.dumps(cs, ensure_ascii=False, indent=0), encoding="utf-8")
    for kind, items in cs.items():
        if kind.endswith("_total"):
            continue
        for k in range(0, len(items), per_sheet):
            sheet(items[k:k + per_sheet], SHEETS / f"{kind}_{k // per_sheet + 1:02d}.jpg", start=k, data=data)
    return {k: len(v) for k, v in cs.items()}


def main(argv: list[str]) -> int:
    if argv == ["sheets"]:
        print(write_sheets(load()))
        return 0
    if argv == ["build"]:
        data = build()
        export(data)
        rows, moved = count_check(data)
        bad = [r for r in rows if r["points"] != r["rectangles"]]
        src = Counter(it["box_source"] for im in data["images"].values() for it in im["boxes"])
        print(len(data["images"]), "images,", sum(src.values()), "boxes", dict(src))
        print(len(bad), "image x zone with boxes != points;", len(moved), "boxes whose feet change zone")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
