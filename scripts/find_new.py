"""What is in a webcam image and not in the ones taken around the same days? (finds far groomers the models miss)

The cameras do not move, so a machine is something that neither the previous nor the next images show. Each image is
reduced to its local contrast (light and haze matter less), compared with its 14 closest neighbours in time, and what
stands out is cut out. Searching by example (scripts/find_like.py) found 0 of 4 far groomers; this finds 3 of 4.
It also brings chairs, clouds, skiers and melting snow: every crop is a lead to check by eye. Images around noon are
skipped, the slopes are full of skiers.

    python scripts/find_new.py snowpark [--only=<text file of image names>]

Reads data/discovery/images, writes data/discovery/new_<camera>.json and contact sheets new_<camera>_<n>.png.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "discovery"
WIDTH = 3334            # working width: a far groomer (70 px of 10 000) is still 20 px wide
NEIGHBOURS, SHOWN_IN = 14, 4     # background = shown in at least this many of the closest images
MARGIN = 6              # contrast above the background to stand out
SKY = 0.36              # top of the image left out
NOON = ("11", "12", "13", "14")
PER_IMAGE, COLS, ROWS, CELL = 3, 10, 9, 150


def contrast(path: Path):
    """Local contrast of an image at working width, and the scale used."""
    import cv2
    import numpy as np

    g = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    k = WIDTH / g.shape[1]
    g = cv2.resize(g, (WIDTH, int(g.shape[0] * k)), interpolation=cv2.INTER_AREA)
    g = cv2.createCLAHE(3, (16, 8)).apply(g).astype(np.float32)
    e = cv2.GaussianBlur(np.abs(g - cv2.GaussianBlur(g, (0, 0), 8)), (0, 0), 2)
    return (e * 2).clip(0, 255).astype(np.uint8), k      # bytes, not floats: hundreds of images stay in memory


def stand_out(maps, scale: float, i: int) -> list[list[float]]:
    """Boxes of image i, strongest first: [score, x0, y0, x1, y1] in pixels of the full image."""
    import cv2
    import numpy as np

    near = sorted((j for j in range(len(maps)) if j != i), key=lambda j: abs(j - i))[:NEIGHBOURS]
    ref = np.sort(np.stack([cv2.dilate(maps[j], np.ones((13, 13))) for j in near]), 0)[-SHOWN_IN]
    d = maps[i].astype(np.float32) - ref - 2 * MARGIN
    d[: int(len(d) * SKY)] = 0
    mask = cv2.morphologyEx((d > 0).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9)))
    boxes = []
    for x, y, w, h, area in cv2.connectedComponentsWithStats(mask)[2][1:]:
        if area >= 40 and 9 <= w <= 700 and h >= 6:
            boxes.append([float(d[y:y + h, x:x + w].clip(0).sum()), *(int(v / scale) for v in (x, y, x + w, y + h))])
    return sorted(boxes, reverse=True)[:10]


def crops(name: str, boxes: list[list[float]]) -> list[tuple]:
    """The strongest places of an image, not twice the same one."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 200_000_000
    img, done, out = None, [], []
    for _, x0, y0, x1, y1 in boxes:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if len(done) == PER_IMAGE or any(abs(cx - a) < 250 and abs(cy - b) < 150 for a, b in done):
            continue
        done.append((cx, cy))
        img = img or Image.open(OUT / "images" / name).convert("RGB")
        h = max(x1 - x0, y1 - y0, 110) * 0.75
        c = img.crop([int(v) for v in (cx - h, cy - h, cx + h, cy + h)]).resize((CELL - 2, CELL - 2))
        out.append((f"{name.split('_')[1][2:-4]} {cx:.0f},{cy:.0f}", ImageOps.autocontrast(c, cutoff=1)))
    return out


def main() -> None:
    import numpy as np
    from PIL import Image, ImageDraw

    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    camera = sys.argv[1]
    only = next((set(Path(a[7:]).read_text(encoding="utf-8").split()) for a in sys.argv if a.startswith("--only=")), None)
    files = sorted((OUT / "images").glob(f"{camera}_*.jpg"))
    with ThreadPoolExecutor(4) as pool:
        loaded = list(pool.map(contrast, files))
    found, alone = {}, 0
    for shape in dict.fromkeys(m.shape for m, _ in loaded):          # a camera moved during the season = another framing
        kept = [(f, m, k) for f, (m, k) in zip(files, loaded, strict=True) if m.shape == shape]
        if len(kept) < SHOWN_IN + 2:
            alone += len(kept)
            continue
        maps = [m for _, m, _ in kept]
        todo = [i for i, (f, _, _) in enumerate(kept) if f.stem[-4:-2] not in NOON and (only is None or f.name in only)]
        with ThreadPoolExecutor(4) as pool:
            boxes = pool.map(lambda i, kept=kept, maps=maps: stand_out(maps, kept[i][2], i), todo)
            found.update(zip((kept[i][0].name for i in todo), boxes, strict=True))
    (OUT / f"new_{camera}.json").write_text(json.dumps(found), encoding="utf-8")
    with ThreadPoolExecutor(4) as pool:
        cells = [c for part in pool.map(lambda it: crops(*it), found.items()) for c in part]
    for old in OUT.glob(f"new_{camera}_*.png"):
        old.unlink()
    for p in range(0, len(cells), COLS * ROWS):
        sheet = Image.new("RGB", (CELL * COLS, (CELL + 12) * ROWS), "white")
        draw = ImageDraw.Draw(sheet)
        for i, (text, c) in enumerate(cells[p:p + COLS * ROWS]):
            x, y = i % COLS * CELL, i // COLS * (CELL + 12)
            sheet.paste(c, (x, y + 12))
            draw.text((x, y), text, fill="black")
        sheet.save(OUT / f"new_{camera}_{p // (COLS * ROWS)}.png")
    print(camera, len(files), "images,", alone, "with a framing too rare to compare,", len(found), "compared,", len(cells),
          "crops,", int(np.ceil(len(cells) / (COLS * ROWS))), "sheets")


if __name__ == "__main__":
    main()
