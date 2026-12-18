"""Is the image a real view, or a badly stitched one? (ADR 0052)

Some panoramas come out of the camera's stitching with the scene printed twice, one copy lower down and
see-through (seen live on Mont-Blanc on 2026-12-16, and once in the reference set, MTB-40). Counting such an
image gives a number that means nothing, so the service rejects it and records "pas de donnée".

The test: an image that holds a second copy of itself, shifted down by d pixels, correlates with itself shifted
by d. We correlate the vertical edges (pylons, trees, signs) with themselves shifted down, and measure how far
the best peak beyond 15 % of the height rises above the lowest point before it. A real view decays smoothly
(no peak); a doubled one rises again at the shift.

Measured (ADR 0052): clean images 0.10 at most (299 images: the 269 clean reference images and 30 live ones),
doubled ones 0.15 (MTB-40) and 0.20 (Mont-Blanc live). Threshold 0.12.

Only panoramas are tested (at least PANORAMA times wider than high): only a stitched image can be badly stitched.
A single 16:9 shot is not: SnowPark's 4K view (17/12/2026) scored 0.18 on the rails and tables of its terrace
in the foreground, a false alarm (ADR 0057).

The copy is looked for between 15 % and 55 % of the height: the real doubles sit at 34 % (Mont-Blanc live) and
36 % (MTB-40), and the test was validated on copies at 20 to 50 %. Arpette's 360-degree panorama repeats its
own ridge lines about 66 % lower and scored 0.12 to 0.14 there on clean images: 10 false alarms out of 99
archive images (17/12/2026, ADR 0052)."""
from __future__ import annotations

import numpy as np
from PIL import Image

GHOST_MIN = 0.12        # prominence from which an image is called doubled
WIDTH = 1200            # the image is scaled to this width first: the test is cheap and independent of the size
MAX_HEIGHT = 400        # ...and to at most this height: a tall, narrow image cannot make the test run for minutes
MIN_SHIFT = 0.15        # a peak closer than this (in image heights) is the scene's own texture, not a copy
MAX_SHIFT = 0.55        # ...and one farther than this is the panorama's own layout (Arpette's ridges at 66 %)
PANORAMA = 2.5          # width / height from which an image is a stitched panorama (the reference ones: 4.7 to 6.8)


def ghost(img: Image.Image) -> tuple[float, float]:
    """(prominence, shift): how strongly the image repeats itself lower down, and by how much of its height."""
    g = img.convert("L")
    scale = min(WIDTH / g.width, MAX_HEIGHT / g.height)    # panoramas are wide: they always end up WIDTH wide
    w, h = max(32, round(g.width * scale)), max(32, round(g.height * scale))
    edges = np.abs(np.diff(np.asarray(g.resize((w, h), Image.BILINEAR), dtype=np.float32), axis=1))
    shifts = np.arange(max(2, h // 20), int(h * 0.7))
    corr = np.empty(len(shifts))
    for i, d in enumerate(shifts):
        x, y = edges[:-d].ravel(), edges[d:].ravel()
        x, y = x - x.mean(), y - y.mean()
        corr[i] = (x * y).sum() / (np.sqrt((x * x).sum() * (y * y).sum()) + 1e-9)
    i = int(np.argmax(np.where((shifts >= MIN_SHIFT * h) & (shifts <= MAX_SHIFT * h), corr, -np.inf)))
    return float(corr[i] - corr[: i + 1].min()), float(shifts[i] / h)


def is_doubled(img: Image.Image) -> tuple[bool, float, float]:
    if img.width < PANORAMA * img.height:          # one shot, not stitched: nothing to be stitched badly
        return False, 0.0, 0.0
    score, shift = ghost(img)
    return score >= GHOST_MIN, score, shift
