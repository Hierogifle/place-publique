"""Calibrate the doubled-image test (ADR 0052) on the reference images and the live images of the day.

    python scripts/integrity_calibration.py

Prints the score of every image above the threshold, the highest clean scores, and how many artificial
doublings of the clean images are caught (the scene blended with itself 20 to 50 % of the height lower).
MTB-40 is doubled in the reference set itself (seen by eye), so it counts as a doubled image, not a clean one.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flowview.integrity import GHOST_MIN, WIDTH, ghost

DOUBLED = {"MTB-40"}                         # doubled images of the reference set, checked by eye


def main() -> None:
    ref = sorted(Path("data/reference/images").glob("*.jpg"))
    live = sorted(Path("data/app/station/media").glob("cam*.jpg"))
    scores = {p.name: ghost(Image.open(p))[0] for p in ref + live}
    rejected = {k: v for k, v in scores.items() if v >= GHOST_MIN}
    print(f"threshold {GHOST_MIN}: {len(rejected)} of {len(scores)} images rejected")
    for k, v in sorted(rejected.items(), key=lambda kv: -kv[1])[:10]:
        print(f"  {v:.3f}  {k}")
    clean = {k: v for k, v in scores.items() if k[:6] not in DOUBLED and k not in rejected}
    print("highest clean:", ", ".join(f"{k} {v:.3f}" for k, v in sorted(clean.items(), key=lambda kv: -kv[1])[:3]))

    random.seed(0)
    paths = [p for p in ref if p.name[:6] not in DOUBLED]
    for alpha in (0.5, 0.35, 0.2):
        caught = 0
        for p in paths:
            im = Image.open(p).convert("L")
            a = np.asarray(im.resize((WIDTH, round(im.height * WIDTH / im.width))), dtype=np.float32)
            d = int(a.shape[0] * random.uniform(0.2, 0.5))
            a[d:] = (1 - alpha) * a[d:] + alpha * a[:-d]
            caught += ghost(Image.fromarray(a.astype(np.uint8)))[0] >= GHOST_MIN
        print(f"artificial doubling at {alpha:.0%}: {caught}/{len(paths)} caught")


if __name__ == "__main__":
    main()
