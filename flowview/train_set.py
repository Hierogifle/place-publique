"""Step 3b of notebook 05: the training set, cut from the boxes of step 1, without leakage into the test half.

Split (by image, never by tile: two tiles of one panorama share people at their overlap):
- **test**: the test half of ADR 0041 (109 images), untouched: never cut into tiles, never seen by training or tuning;
- the tuning half (131 images) is split again, within each camera x moment: one image in four goes to
  **validation** (to pick the epoch and the training hyperparameters), the others to **training**.

Tiles are cut from the images the annotators saw (sessions A_pistes and B_reference: grey outside the annotated
zones), so that the model never learns "a person not annotated" as background. Labels: the ground-truth boxes plus
the people the review by eye found without a point (flowview.boxes.proposed_additions); the doubtful cases and the
unseen low-score candidates are greyed out too (flowview.boxes.unsure_regions). Tiles of 640 px, as the service,
fed to the model at 1 280 px. Almost fully grey tiles are skipped. A box cut by a tile edge is kept if at least 40 %
of it is inside the tile, else dropped.

Classes come from flowview.boxes.TRAIN_CLASSES (only `personne` today). New classes are appended at the end, so the
ids of the old ones never change; a new class must then be annotated on **every** training image, or the images
without it teach the model that it is background.

    python -m flowview.train_set build     # data/reference/boxes/dataset/ (out of Git) and its data.yaml
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from flowview import boxes as bx
from flowview import evaluate as ev
from flowview.preannotate import mostly_grey, tiles

DATASET = bx.OUT / "dataset"
SPLIT = bx.OUT / "split.json"                      # which image goes where (file names only), in Git
TILE, OVERLAP, MIN_VISIBLE = 640, 0.2, 0.4
SOURCES = {"A": Path("data/reference/sessions/A_pistes"), "B": Path("data/reference/sessions/B_reference")}


def make_split() -> dict[str, list[str]]:
    gt = ev.load_gt()
    tune, test = ev.split(gt)
    strata = defaultdict(list)
    for f in tune:
        strata[(gt[f]["camera"], gt[f]["moment"])].append(f)
    train, val = [], []
    for fs in strata.values():
        for k, f in enumerate(sorted(fs)):
            (val if k % 4 == 1 else train).append(f)       # one in four, deterministic
    out = {"train": sorted(train), "val": sorted(val), "test": sorted(test)}
    SPLIT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def tile_labels(items: list[dict], window, classes: list[str]) -> list[str]:
    x0, y0, x1, y1 = window
    w, h = x1 - x0, y1 - y0
    lines = []
    for it in items:
        if it["label"] not in classes:
            continue
        b = it["box"]
        cx0, cy0, cx1, cy1 = max(b[0], x0), max(b[1], y0), min(b[2], x1), min(b[3], y1)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        area = (b[2] - b[0]) * (b[3] - b[1])
        if area <= 0 or (cx1 - cx0) * (cy1 - cy0) / area < MIN_VISIBLE:
            continue
        lines.append(f"{classes.index(it['label'])} {((cx0 + cx1) / 2 - x0) / w:.6f} {((cy0 + cy1) / 2 - y0) / h:.6f} "
                     f"{(cx1 - cx0) / w:.6f} {(cy1 - cy0) / h:.6f}")
    return lines


def build(classes: list[str] | None = None) -> dict:
    from PIL import Image, ImageDraw

    classes = classes or bx.TRAIN_CLASSES
    data = bx.load()
    split = make_split()
    added = defaultdict(list)
    for a in bx.proposed_additions(data):          # people the review saw without a point (verdict P)
        added[a["file"]].append(a)
    unsure = bx.unsure_regions(data)
    stats = {}
    for part in ("train", "val"):
        (DATASET / part / "images").mkdir(parents=True, exist_ok=True)
        (DATASET / part / "labels").mkdir(parents=True, exist_ok=True)
        n_tiles, n_boxes, empty = 0, 0, 0
        for f in split[part]:
            im = data["images"][f]
            img = Image.open(SOURCES[im["session"]] / f).convert("RGB")
            draw = ImageDraw.Draw(img)
            for b in unsure.get(f, []):                 # neither person nor background: greyed like the outside
                pw, ph = 0.1 * (b[2] - b[0]), 0.1 * (b[3] - b[1])
                draw.rectangle([b[0] - pw, b[1] - ph, b[2] + pw, b[3] + ph], fill=(128, 128, 128))
            items = im["boxes"] + added.get(f, [])
            for w in tiles(img.width, img.height, TILE, OVERLAP):
                crop = img.crop(w)
                if mostly_grey(crop):
                    continue
                lines = tile_labels(items, w, classes)
                name = f"{Path(f).stem}_{w[0]}_{w[1]}"
                crop.save(DATASET / part / "images" / f"{name}.jpg", quality=92)
                (DATASET / part / "labels" / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""),
                                                                        encoding="utf-8")
                n_tiles += 1
                n_boxes += len(lines)
                empty += not lines
        stats[part] = {"images": len(split[part]), "tiles": n_tiles, "boxes": n_boxes, "empty tiles": empty}
    yaml = (f"# FlowView training set (flowview.train_set). Test half of ADR 0041 excluded.\n"
            f"path: {DATASET.resolve().as_posix()}\ntrain: train/images\nval: val/images\n"
            f"names:\n" + "".join(f"  {i}: {c}\n" for i, c in enumerate(classes)))
    (DATASET / "data.yaml").write_text(yaml, encoding="utf-8")
    (DATASET / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    stats["lists"] = lists()
    return stats


EMPTY_SHARE = 0.25


def lists(seed: int = 20261218) -> dict[str, int]:
    """Image lists for Ultralytics: every tile with a person, and one empty tile in four (random, seeded).

    Three quarters of the tiles hold nobody; all of them would cost three times the GPU time and teach little more
    than a quarter of them. The data.yaml then points at the lists instead of the folders."""
    import random

    rng = random.Random(seed)
    out = {}
    for part in ("train", "val"):
        keep = []
        for img in sorted((DATASET / part / "images").glob("*.jpg")):
            lab = DATASET / part / "labels" / f"{img.stem}.txt"
            if lab.read_text(encoding="utf-8").strip() or rng.random() < EMPTY_SHARE:
                keep.append(img.resolve().as_posix())
        (DATASET / f"{part}.txt").write_text("\n".join(keep) + "\n", encoding="utf-8")
        out[part] = len(keep)
    yaml = (DATASET / "data.yaml").read_text(encoding="utf-8")
    yaml = yaml.replace("train: train/images", "train: train.txt").replace("val: val/images", "val: val.txt")
    (DATASET / "data.yaml").write_text(yaml, encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    if argv == ["lists"]:
        print(lists())
        return 0
    if argv == ["build"]:
        print(json.dumps(build(), indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
