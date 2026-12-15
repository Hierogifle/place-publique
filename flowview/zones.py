"""Counting zones: polygons drawn per camera, point-in-zone tests, masked images and zone crops.

A zone is where the operator takes a decision (a station, a queue, a terrace). Counts are made
inside zones only (ADR 0028). Polygons are stored in pixels of the reference panorama size and
scaled if an image has another size. A point that falls in two zones belongs to the first one
listed; the config lists zones from smallest to largest, so the most specific zone wins.

Usage (crops of the blind set, outside of the zone greyed out):
    python -m flowview.zones configs/zones_lesarcs.json data/reference/blind_set.csv \
        data/reference/images data/reference/sessions/A_zones [--skip ARC-03]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

Point = tuple[float, float]
GREY = (128, 128, 128)


def load_zones(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["cameras"]


def scaled(polygon: list[list[float]], ref_size: list[int], size: tuple[int, int]) -> list[Point]:
    sx, sy = size[0] / ref_size[0], size[1] / ref_size[1]
    return [(x * sx, y * sy) for x, y in polygon]


def point_in_polygon(p: Point, poly: list[Point]) -> bool:
    """Ray casting; points exactly on an edge may go either way (irrelevant at pixel scale)."""
    x, y = p
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def zone_of(p: Point, camera: dict, size: tuple[int, int]) -> str | None:
    for z in camera["zones"]:
        if point_in_polygon(p, scaled(z["polygon"], camera["image_size"], size)):
            return z["id"]
    return None


def annotated_camera(camera: dict) -> dict:
    """The zone parts that were visible in the session B annotation images.

    Until 2026-12-14 the greying kept one polygon per zone id (a dict keyed by id), so for a zone made of
    several parts only the last part stayed visible (ADR 0039). Ground truth and predictions are compared
    on these parts only for session B.
    """
    last = {z["id"]: z for z in camera["zones"]}
    return camera | {"zones": [z for z in camera["zones"] if last[z["id"]] is z]}


def crop_zone(img: Image.Image, poly: list[Point], margin: int = 40) -> Image.Image:
    """Crop to the zone's bounding box (plus a margin) and grey out everything outside the zone."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    box = (max(0, int(min(xs)) - margin), max(0, int(min(ys)) - margin),
           min(img.width, int(max(xs)) + margin), min(img.height, int(max(ys)) + margin))
    region = img.crop(box).convert("RGB")
    mask = Image.new("L", region.size, 0)
    ImageDraw.Draw(mask).polygon([(x - box[0], y - box[1]) for x, y in poly], fill=255)
    out = Image.new("RGB", region.size, GREY)
    out.paste(region, (0, 0), mask)
    return out


def mask_outside(img: Image.Image, polys: list[list[Point]]) -> Image.Image:
    """Whole image with everything outside the union of the zones greyed out (ADR 0030)."""
    mask = Image.new("L", img.size, 0)
    draw = ImageDraw.Draw(mask)
    for poly in polys:
        draw.polygon(poly, fill=255)
    out = Image.new("RGB", img.size, GREY)
    out.paste(img.convert("RGB"), (0, 0), mask)
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Make zone crops for an annotation session.")
    ap.add_argument("zones")
    ap.add_argument("image_list", help="CSV with slot_id, camera, file columns")
    ap.add_argument("images_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--skip", default="", help="comma-separated slot ids to leave out")
    ap.add_argument("--crops", action="store_true", help="one crop per zone instead of one masked image")
    a = ap.parse_args(argv[1:])
    cams = load_zones(Path(a.zones))
    skip = set(filter(None, a.skip.split(",")))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with Path(a.image_list).open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["slot_id"] in skip or row["camera"] not in cams:
                continue
            cam = cams[row["camera"]]
            with Image.open(Path(a.images_dir) / row["file"]) as img:
                # every part of every zone (a dict keyed by id lost the first parts, ADR 0039)
                parts = [(z["id"], scaled(z["polygon"], cam["image_size"], img.size)) for z in cam["zones"]]
                if not a.crops:
                    mask_outside(img, [poly for _, poly in parts]).save(out / row["file"], quality=95)
                    n += 1
                    continue
                for i, (zid, poly) in enumerate(parts):
                    crop_zone(img, poly).save(out / f"{Path(row['file']).stem}__{zid}_{i}.jpg", quality=95)
                    n += 1
    print(f"{n} images -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
