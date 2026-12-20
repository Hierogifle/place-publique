"""The 3-class training set: personne, dameuse (snow groomer), motoneige (snowmobile).

Three sources, put together:
- the person tiles of flowview.train_set (Arcabulle, Grizzly, Mont-Blanc), unchanged, but for the machines found in
  them (person_images.json: one snowmobile in the 131 images, searched on 19/12/2026): left without a box, they would
  teach the model that a machine is background;
- windows of our webcams around every machine kept, plus windows at the same places without machine
  (data/reference/engines/engines.json: boxes of machines and of every visible person, checked by eye; `grey`
  lists the zones nobody can label, painted grey so that they teach nothing);
- Open Images photos with a snowmobile (openimages.json, boxes of the public dataset), **for training only**:
  validation and test hold nothing but our own webcams.

Split by day, all cameras together: a day is never on both sides. The days already used by the person set keep
their side (flowview.train_set), so its test half stays unseen. The other days are drawn by a seeded search for
the best balance between the three parts.

Two scales: tiles of 640 px as the service, plus, around a machine wider than 350 px (it would be cut by every
tile), one wider view reduced to 640 px. Open Images photos are reduced and laid on a grey 640 px canvas, because
a machine fills such a photo while it is small on our webcams.

Class ids follow flowview.finetune.data_yaml(): COCO's 80 names, then dameuse 80 and motoneige 81.

    python -m flowview.engine_set split     # engines/split.json (days), in Git
    python -m flowview.engine_set build     # engines/dataset/ (out of Git)
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from flowview import train_set as ts
from flowview.preannotate import GREY, tiles

ROOT = Path("data/reference/engines")
DATASET = ROOT / "dataset"
WEBCAM, PHOTOS = Path("data/discovery/images"), Path("data/discovery/openimages/images")
IDS = {"personne": 0, "dameuse": 80, "motoneige": 81}
PARTS, SHARES = ("train", "val", "test"), (0.5, 0.2, 0.3)
WIDE, SEED, EMPTY_SHARE = 350, 20261219, 0.25
REPEAT = 3                                           # training reads each webcam view with a machine three times: they
                                                     # are about 130, among more than 4 000 tiles of persons
CAMERAS = {"ARC": "arcabulle", "GRZ": "grizzly", "MTB": "mont-blanc"}


def load() -> list[dict]:
    return json.loads((ROOT / "engines.json").read_text(encoding="utf-8"))


def camera_day(name: str) -> tuple[str, str]:
    cam, stamp = name.split("_")
    return cam, stamp[:8]


def imposed(windows: list[dict]) -> dict[str, str]:
    """Days whose side is already fixed by the person set (same camera, same day); test wins, then validation."""
    side = defaultdict(set)
    for part, files in json.loads(ts.SPLIT.read_text(encoding="utf-8")).items():
        for f in files:
            slot, day = camera_day(f)
            side[(CAMERAS[slot[:3]], day)].add(part)
    out = {}
    for w in windows:
        key = camera_day(w["file"])
        for part in ("train", "val", "test"):
            if part in side.get(key, ()) and PARTS.index(part) >= PARTS.index(out.get(key[1], "train")):
                out[key[1]] = part
    return out


def kinds(w: dict) -> Counter:
    """What the split must balance: machines by class, the snowmobiles at the foot of SnowPark apart."""
    c = Counter(b["label"] + ("-pied" if b.get("spot") == "pied" else "") for b in w["boxes"])
    c[camera_day(w["file"])[0] + ("" if c else " vide")] += 1
    return c


def make_split(tries: int = 20000) -> dict[str, str]:
    windows = load()
    fixed = imposed(windows)
    per_day = defaultdict(Counter)
    for w in windows:
        per_day[camera_day(w["file"])[1]].update(kinds(w))
    total = sum(per_day.values(), Counter())
    weight = {"dameuse": 4, "motoneige": 4, "motoneige-pied": 2, "personne": 1}
    free, rng, best = sorted(set(per_day) - set(fixed)), random.Random(SEED), None
    for _ in range(tries):
        days = fixed | {d: rng.choices(PARTS, SHARES)[0] for d in free}
        got = {p: Counter() for p in PARTS}
        for d, p in days.items():
            got[p].update(per_day[d])
        cost = sum(weight.get(k, 0.5) * abs(got[p][k] / n - s) for k, n in total.items() for p, s in zip(PARTS, SHARES))
        if best is None or cost < best[0]:
            best = (cost, days)
    out = dict(sorted(best[1].items()))
    (ROOT / "split.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def lines(boxes: list[dict], view, size: int = ts.TILE) -> list[str]:
    """YOLO labels of one view; same rule as the person tiles: a box cut to less than 40 % is dropped."""
    out = []
    for label, i in IDS.items():
        out += [f"{i}{s[1:]}" for s in ts.tile_labels(boxes, view, [label])]
    return out


def save(part: str, name: str, img, labels: list[str]) -> None:
    img.save(DATASET / part / "images" / f"{name}.jpg", quality=92)
    (DATASET / part / "labels" / f"{name}.txt").write_text("".join(s + "\n" for s in labels), encoding="utf-8")


def webcam_views(w: dict, img):
    """(view, image) of one window: the 640 px tiles, then one wider view per large machine."""
    x0, y0, x1, y1 = w["window"]
    for a, b, c, d in tiles(x1 - x0, y1 - y0, ts.TILE, ts.OVERLAP):
        yield (a + x0, b + y0, c + x0, d + y0), None
    for b in w["boxes"]:
        bw = max(b["box"][2] - b["box"][0], b["box"][3] - b["box"][1])
        if b["label"] == "personne" or bw <= WIDE:
            continue
        s = min(int(bw * 1.8), x1 - x0, y1 - y0)
        cx, cy = (b["box"][0] + b["box"][2]) // 2, (b["box"][1] + b["box"][3]) // 2
        a, t = min(max(x0, cx - s // 2), x1 - s), min(max(y0, cy - s // 2), y1 - s)
        yield (a, t, a + s, t + s), ts.TILE


def with_machine(part: str, tile: Path, machines: dict[str, list[dict]], count) -> bool:
    """A person tile that shows a machine of person_images.json: copied here with the machine's box added."""
    import shutil

    image, x0, y0 = tile.stem.rsplit("_", 2)
    x0, y0 = int(x0), int(y0)
    extra = lines(machines.get(f"{image}.jpg", []), (x0, y0, x0 + ts.TILE, y0 + ts.TILE))
    if not extra:
        return False
    old = (tile.parents[1] / "labels" / f"{tile.stem}.txt").read_text(encoding="utf-8").split("\n")
    labels = [s for s in old if s] + extra
    shutil.copy(tile, DATASET / part / "images" / tile.name)
    (DATASET / part / "labels" / f"{tile.stem}.txt").write_text("".join(s + "\n" for s in labels), encoding="utf-8")
    count(part, "webcams", labels, tile.stem)
    return True


def build() -> dict:
    import shutil

    from PIL import Image, ImageDraw

    Image.MAX_IMAGE_PIXELS = None                        # our own panoramas, up to 12 552 px wide
    days, rng = json.loads((ROOT / "split.json").read_text(encoding="utf-8")), random.Random(SEED)
    if DATASET.exists():
        shutil.rmtree(DATASET)
    for p in PARTS:
        for k in ("images", "labels"):
            (DATASET / p / k).mkdir(parents=True)
    stats, lists = {p: Counter() for p in PARTS}, defaultdict(list)

    def count(part, source, labels, name):
        stats[part][f"vues {source}"] += 1
        for s in labels:
            stats[part][f"{next(k for k, v in IDS.items() if v == int(s.split()[0]))} {source}"] += 1
        machine = part == "train" and source == "webcams" and any(not s.startswith("0 ") for s in labels)
        lists[part] += [(DATASET / part / "images" / f"{name}.jpg").resolve().as_posix()] * (REPEAT if machine else 1)

    for w in load():
        part, img = days[camera_day(w["file"])[1]], Image.open(WEBCAM / w["file"]).convert("RGB")
        draw = ImageDraw.Draw(img)
        for z in w["grey"]:
            draw.rectangle(z, fill=GREY)
        for view, resize in webcam_views(w, img):
            crop, labels = img.crop(view), lines(w["boxes"], view)
            if resize:
                crop = crop.resize((resize, resize), Image.LANCZOS)
            if not labels and part == "train" and rng.random() > 2 * EMPTY_SHARE:
                continue                                  # half of the empty views; validation and test keep them all
            name = f"{Path(w['file']).stem}_{view[0]}_{view[1]}_{view[2] - view[0]}"
            save(part, name, crop, labels)
            count(part, "webcams", labels, name)
    for p in json.loads((ROOT / "openimages.json").read_text(encoding="utf-8")):
        img = Image.open(PHOTOS / f"{p['id']}.jpg").convert("RGB")
        draw = ImageDraw.Draw(img)
        for z in p["grey"]:
            draw.rectangle(z, fill=GREY)
        s = rng.uniform(240, 640) / max(img.size)
        small = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
        dx, dy = rng.randint(0, ts.TILE - small.width), rng.randint(0, ts.TILE - small.height)
        canvas = Image.new("RGB", (ts.TILE, ts.TILE), GREY)
        canvas.paste(small, (dx, dy))
        boxes = [{"label": b["label"], "box": [b["box"][0] * s + dx, b["box"][1] * s + dy, b["box"][2] * s + dx,
                                                b["box"][3] * s + dy]} for b in p["boxes"]]
        boxes = [b for b in boxes if min(b["box"][2] - b["box"][0], b["box"][3] - b["box"][1]) >= 4]
        labels = lines(boxes, (0, 0, ts.TILE, ts.TILE))
        save("train", f"oi_{p['id']}", canvas, labels)
        count("train", "photos publiques", labels, f"oi_{p['id']}")
    machines = json.loads((ROOT / "person_images.json").read_text(encoding="utf-8"))
    for part in ("train", "val"):                        # the person tiles, where they are: same ids (personne = 0)
        kept = [x for x in (ts.DATASET / f"{part}.txt").read_text(encoding="utf-8").split("\n") if x]
        kept = [x for x in kept if not with_machine(part, Path(x), machines, count)]
        lists[f"{part}_all"] = kept + lists[part]
        stats[part]["tuiles personnes"] = len(kept)
    for name, files in lists.items():
        (DATASET / f"{name}.txt").write_text("\n".join(files) + "\n", encoding="utf-8")
    write_yaml()
    (DATASET / "stats.json").write_text(json.dumps(stats, indent=1, ensure_ascii=False), encoding="utf-8")
    return stats


def write_yaml() -> None:
    from ultralytics.utils import ROOT as UL
    from ultralytics.utils import YAML

    names = YAML.load(UL / "cfg/datasets/coco.yaml")["names"] | {80: "dameuse", 81: "motoneige"}
    head = f"# FlowView, 3 classes (flowview.engine_set)\npath: {DATASET.resolve().as_posix()}\n"
    body = "names:\n" + "".join(f"  {i}: {n}\n" for i, n in names.items())
    (DATASET / "data.yaml").write_text(head + "train: train_all.txt\nval: val_all.txt\n" + body, encoding="utf-8")
    (DATASET / "data_test.yaml").write_text(head + "train: train_all.txt\nval: test.txt\n" + body, encoding="utf-8")


def main(argv: list[str]) -> int:
    if argv == ["split"]:
        days, got = make_split(), {p: Counter() for p in PARTS}
        for w in load():
            got[days[camera_day(w["file"])[1]]].update(kinds(w))
        for p in PARTS:
            print(p, sum(v == p for v in days.values()), "jours", dict(got[p]))
        return 0
    if argv == ["build"]:
        print(json.dumps(build(), indent=1, ensure_ascii=False))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
