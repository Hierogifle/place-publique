"""Where does the model see people, over the whole view? One traffic map per camera (no ground truth needed).

    python scripts/passage_maps.py --detect   -> runs the service's detector on every tile of the 80 images per camera
    python scripts/passage_maps.py            -> data/reference/quality/passage_<camera>.png (not in Git: real views)

Same model, tiles and per-camera thresholds as the service (configs/detector.json), but no zone filter: every
tile of the image is read. Day images only (opening hours): at night nobody skis.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flowview import evaluate as ev
from flowview import quality as q
from flowview.preannotate import cut_by_tile, nms, tiles

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reliability_maps import INK, NAMES, OUT, SIGMA, background, blur, density

CACHE = ev.CACHE / "yolo26n-tiles640x2-full.json"
CELLS_X, CELLS_Y = 24, 5
# one warm sequential ramp, light = some traffic, dark = busiest; below the first step the view stays clear
RAMP = ["#fde08a", "#f6a13a", "#e0592b", "#a3201f"]


def nice(v: float) -> int:
    """Round to 1, 2 or 5 times a power of ten, so the legend reads easily."""
    e = 10 ** np.floor(np.log10(max(v, 1)))
    return int(min((1, 2, 5, 10), key=lambda m: abs(m * e - v)) * e)


def steps(per100_blocks: np.ndarray) -> list[int]:
    """Band edges from this camera's own busy blocks: each camera uses its whole colour range."""
    busy = per100_blocks[per100_blocks >= 1]
    edges = [max(1, nice(np.percentile(busy, p))) for p in (25, 55, 85)] if len(busy) else [1, 2, 5]
    out = [edges[0]]
    for e in edges[1:]:
        out.append(e if e > out[-1] else nice(out[-1] * 2.5))
    return out


def detect(device: str = "0") -> None:
    from ultralytics import YOLO

    cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
    model = YOLO(cfg["weights"])
    files = sorted(p.name for p in ev.IMAGES.glob("*.jpg") if p.name[:3] in NAMES)
    out = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {"images": {}}
    for i, f in enumerate(files, 1):
        if f in out["images"]:
            continue
        img = Image.open(ev.IMAGES / f).convert("RGB")
        windows = tiles(img.width, img.height, cfg["tile"], 0.25)
        dets = []
        for k in range(0, len(windows), ev.BATCH):
            chunk = windows[k:k + ev.BATCH]
            results = model.predict([img.crop(w) for w in chunk], imgsz=cfg["imgsz"], conf=ev.CACHE_CONF,
                                    device=device, classes=[0], verbose=False)
            for (x0, y0, x1, y1), r in zip(chunk, results):
                for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                    if not cut_by_tile(b, (x0, y0, x1, y1), img.size):
                        dets.append({"cls": 0, "conf": float(c), "box": [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]})
        out["images"][f] = [[round(v, 1) for v in d["box"]] + [round(d["conf"], 3)] for d in nms(dets)]
        print(f"[{i}/{len(files)}] {f}: {len(out['images'][f])}", flush=True)
        if i % 10 == 0:
            CACHE.write_text(json.dumps(out), encoding="utf-8")
    CACHE.write_text(json.dumps(out), encoding="utf-8")


def feet(short: str, dets: dict, gt: dict, cfg: dict) -> tuple[np.ndarray, int]:
    """Relative feet positions of every kept detection, each image with the threshold of its hour."""
    day = cfg["conf"].get(ev.CAMERA[short], cfg["conf"]["default"])
    files = [f for f in dets["images"] if f.startswith(short) and gt[f]["moment"] in ev.OPERATING]
    xy = []
    for f in files:
        w, h = Image.open(ev.IMAGES / f).size
        conf = day
        xy += [((b[0] + b[2]) / 2 / w, b[3] / h) for b in dets["images"][f] if b[4] >= conf]
    return np.array(xy).reshape(-1, 2), len(files)


def draw(short: str, dets: dict, gt: dict, truth: dict, cfg: dict) -> Path:
    bg, _ = background(short, gt, truth)
    W, H = bg.size
    xy, n_img = feet(short, dets, gt, cfg)
    # smoothed people per 100 images, per area of one counting block
    block = (W / CELLS_X) * (H / CELLS_Y)
    k = blur(SIGMA * W)
    dens = density(xy, np.ones(len(xy)), (H, W), k) / (k.sum() ** 2) * block * 100 / n_img
    cx = np.minimum((xy[:, 0] * CELLS_X).astype(int), CELLS_X - 1)
    cy = np.minimum((xy[:, 1] * CELLS_Y).astype(int), CELLS_Y - 1)
    per100 = np.zeros((CELLS_X, CELLS_Y))
    np.add.at(per100, (cx, cy), 100 / n_img)
    edges = steps(per100.ravel())
    lows = [nice(edges[0] / 2)] + edges
    rgba = np.zeros((H, W, 4))
    for i, colour in enumerate(RAMP):
        hi = lows[i + 1] if i + 1 < len(RAMP) else np.inf
        rgba[(dens >= lows[i]) & (dens < hi)] = matplotlib.colors.to_rgba(colour, 0.55)
    labels = [f"{lows[0]:g} à {lows[1]:g}"] + [f"{lows[i]:g} à {lows[i + 1]:g}" for i in range(1, 3)] + \
             [f"plus de {lows[3]:g}"]

    fig_w = 18
    fig, ax = plt.subplots(figsize=(fig_w, fig_w * H / W + 1.7))
    ax.imshow(bg)
    ax.imshow(rgba)
    for i in range(CELLS_X):
        for j in range(CELLS_Y):
            if per100[i, j] >= 1:
                ax.text((i + .5) * W / CELLS_X, (j + .5) * H / CELLS_Y, f"{per100[i, j]:.0f}",
                        ha="center", va="center", fontsize=10, fontweight="bold", color="white",
                        path_effects=[pe.withStroke(linewidth=2.6, foreground=INK)])
    for i in range(1, CELLS_X):
        ax.axvline(i * W / CELLS_X, color="white", lw=0.3, alpha=0.35)
    for j in range(1, CELLS_Y):
        ax.axhline(j * H / CELLS_Y, color="white", lw=0.3, alpha=0.35)
    ax.set_axis_off()
    ax.set_title(f"{NAMES[short]} : où le modèle voit passer des gens ({n_img} images de jour, 9 h - 16 h 30)",
                 loc="left", fontsize=16, fontweight="bold", color=INK, pad=10)
    ax.text(0, -0.02, "Chiffre par case : personnes détectées pour 100 images. Aucune vérification humaine : "
            "c'est la fréquentation vue par le modèle, fausses détections comprises. "
            "Sans couleur ni chiffre : presque personne.",
            transform=ax.transAxes, fontsize=11, color=INK, va="top")
    ax.legend(handles=[Patch(fc=c, alpha=.8, label=lab) for c, lab in zip(RAMP, labels)],
              title="Personnes pour 100 images", loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=4,
              frameon=False, fontsize=11, title_fontsize=11)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"passage_{ev.CAMERA[short]}.png"
    fig.savefig(path, dpi=100, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def main() -> None:
    if "--detect" in sys.argv:
        detect()
        return
    gt = ev.load_gt()
    dets = json.loads(CACHE.read_text(encoding="utf-8"))
    truth = q.truth_points()
    cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
    for short in NAMES:
        print(draw(short, dets, gt, truth, cfg))


if __name__ == "__main__":
    main()
