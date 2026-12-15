"""Draw one readable reliability map per camera (ADR 0042): where does the model count well?

    python scripts/reliability_maps.py      -> data/reference/quality/fiabilite_<camera>.png (not in Git: real views)

Background: a real midday view with every annotated person blurred. Over each zone, three plain colours:
green = reliable (finds >= 85 % of the skiers and >= 85 % of its detections are real), orange = indicative
(>= 70 %), red = weak; hatched = too few skiers there to judge. The map is smoothed along the slope from every
day image of session B, with the service's own thresholds.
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
from matplotlib.path import Path as MplPath
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flowview import evaluate as ev
from flowview import quality as q
from flowview.zones import load_zones, scaled

OUT = Path("data/reference/quality")
GREEN, ORANGE, RED, INK = "#2f8f5b", "#e8a23a", "#c8442f", "#1f3140"
NAMES = {"ARC": "Arcabulle", "GRZ": "Grizzly", "MTB": "Mont-Blanc"}
WIDTH = 2400              # pixels of the drawn map
SIGMA = 0.010             # smoothing, as a share of the image width
MIN_WEIGHT = 6.0          # fewer (smoothed) skiers than this around a point: not enough to judge


def blur(kernel_px: float) -> np.ndarray:
    r = int(3 * kernel_px)
    x = np.arange(-r, r + 1)
    return np.exp(-0.5 * (x / kernel_px) ** 2)    # peak 1: a smoothed value reads as "skiers around here"


def smooth(a: np.ndarray, k: np.ndarray) -> np.ndarray:
    a = np.apply_along_axis(lambda r: np.convolve(r, k, mode="same"), 1, a)
    return np.apply_along_axis(lambda c: np.convolve(c, k, mode="same"), 0, a)


def points(short: str, dets: dict, gt: dict, truth: dict, cfg: dict):
    """Relative feet positions of true people (found or not) and detections (real or not), all day images."""
    conf = cfg["conf"].get(ev.CAMERA[short], cfg["conf"]["default"])
    people, found, boxes, real = [], [], [], []
    for f in sorted(truth):
        if not f.startswith(short) or gt[f]["moment"] not in ev.OPERATING:
            continue
        ps, bs, (w, h) = q.in_zone_items(f, dets, conf, truth)
        fo, us = q.match(ps, bs)
        people += [(p["foot_x"] / w, p["foot_y"] / h) for p in ps]
        found += fo
        boxes += [((b[0] + b[2]) / 2 / w, b[3] / h) for b in bs]
        real += us
    return np.array(people), np.array(found, float), np.array(boxes), np.array(real, float)


def density(xy: np.ndarray, weights: np.ndarray, shape: tuple[int, int], k: np.ndarray) -> np.ndarray:
    H, W = shape
    if not len(xy):
        return np.zeros(shape)
    a, _, _ = np.histogram2d(xy[:, 1] * H, xy[:, 0] * W, bins=(H, W), range=((0, H), (0, W)), weights=weights)
    return smooth(a, k)


def background(short: str, gt: dict, truth: dict) -> tuple[Image.Image, str]:
    """A midday view with every annotated person blurred."""
    f = next(f for f in sorted(truth) if f.startswith(short) and gt[f]["moment"] == "midi")
    im = Image.open(ev.IMAGES / f).convert("RGB")
    for p in truth[f]:
        x0, y0, x1, y1 = p["box"]
        pad = max(3, int(0.3 * (y1 - y0)))
        b = (max(0, int(x0) - pad), max(0, int(y0) - pad), min(im.width, int(x1) + pad), min(im.height, int(y1) + pad))
        if b[2] > b[0] and b[3] > b[1]:
            im.paste(im.crop(b).filter(ImageFilter.GaussianBlur(max(3, (b[3] - b[1]) / 3))), b)
    return im.resize((WIDTH, round(WIDTH * im.height / im.width)), Image.LANCZOS), f


def draw(short: str, dets: dict, gt: dict, truth: dict, cfg: dict, rel: dict) -> Path:
    bg, _ = background(short, gt, truth)
    W, H = bg.size
    k = blur(SIGMA * W)
    people, found, boxes, real = points(short, dets, gt, truth, cfg)
    n_all, n_found = density(people, np.ones(len(people)), (H, W), k), density(people, found, (H, W), k)
    d_all, d_real = density(boxes, np.ones(len(boxes)), (H, W), k), density(boxes, real, (H, W), k)
    with np.errstate(invalid="ignore", divide="ignore"):
        recall, precision = n_found / n_all, d_real / d_all
    score = np.fmin(recall, np.where(d_all > 0.5, precision, recall))    # the weaker of the two

    cam = load_zones(ev.ZONES)[ev.CAMERA[short]]
    yy, xx = np.mgrid[0:H, 0:W]
    centres = np.c_[xx.ravel() + 0.5, yy.ravel() + 0.5]
    inside = np.zeros(H * W, bool)
    polys = []
    for z in cam["zones"]:
        poly = np.array(scaled(z["polygon"], cam["image_size"], (W, H)))
        polys.append((z["id"], poly))
        inside |= MplPath(poly).contains_points(centres)
    inside = inside.reshape(H, W)

    rgba = np.zeros((H, W, 4))
    judged = inside & (n_all >= MIN_WEIGHT)
    for colour, sel in ((GREEN, judged & (score >= 0.85)), (ORANGE, judged & (score >= 0.70) & (score < 0.85)),
                        (RED, judged & (score < 0.70))):
        rgba[sel] = matplotlib.colors.to_rgba(colour, 0.58)

    fig_w = 18
    img_h = fig_w * H / W
    table_h = 0.36 * (len({z["id"] for z in cam["zones"]}) + 1)
    fig = plt.figure(figsize=(fig_w, img_h + table_h + 1.6))
    ax = fig.add_axes([0, (table_h + 0.75) / (img_h + table_h + 1.6), 1, img_h / (img_h + table_h + 1.6)])
    ax.imshow(bg)
    unjudged = np.ma.masked_where(~(inside & ~judged), np.ones((H, W)))
    ax.contourf(unjudged, levels=[0.5, 1.5], colors="none", hatches=["////"], extend="neither")
    ax.imshow(rgba)
    stats = rel["cameras"][ev.CAMERA[short]]["zones"]
    for zid, poly in polys:
        ax.plot(*np.vstack([poly, poly[:1]]).T, color="white", lw=2.2)
        ax.plot(*np.vstack([poly, poly[:1]]).T, color=INK, lw=0.8)
    colour_of = {"fiable": GREEN, "indicative": ORANGE, "faible": RED}
    rows, seen = [], set()
    for zid, poly in polys:
        if zid in seen:
            continue
        seen.add(zid)
        parts = [p for z, p in polys if z == zid]
        biggest = max(parts, key=lambda p: np.ptp(p[:, 0]) * np.ptp(p[:, 1]))
        cx, cy = biggest.mean(0)
        st = stats.get(zid)
        ax.text(cx, cy, zid.split("-")[1], ha="center", va="center", fontsize=13, fontweight="bold", color="white",
                bbox={"boxstyle": "circle,pad=0.35", "fc": colour_of.get(st["level"], "#7d8a94") if st else "#7d8a94",
                      "ec": "white", "lw": 1.5})
        if st:
            rows.append([zid.split("-")[1], st["level"], f"{st['recall'] * 100:.0f} %", f"{st['precision'] * 100:.0f} %",
                         f"{st['people']:,}".replace(",", " ")])
    rows.sort()
    tab = fig.add_axes([0.2, 0.02, 0.6, table_h / (img_h + table_h + 1.6)])
    tab.set_axis_off()
    t = tab.table(cellText=rows, colLabels=["Zone", "Mesure", "Skieurs retrouvés", "Détections justes", "Skieurs vérifiés"],
                  loc="upper center", cellLoc="center", colLoc="center")
    t.auto_set_font_size(False)
    t.set_fontsize(11)
    t.scale(1, 1.5)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#d5dbe0")
        if r == 0:
            cell.set_text_props(fontweight="bold", color=INK)
            cell.set_facecolor("#f1f4f6")
        elif c == 1:
            cell.set_text_props(color="white", fontweight="bold")
            cell.set_facecolor(colour_of.get(rows[r - 1][1], "#7d8a94"))
    ax.set_axis_off()
    ax.set_title(f"{NAMES[short]} : où le modèle compte bien", loc="left", fontsize=17, color=INK, pad=14,
                 fontweight="bold")
    ax.legend(handles=[Patch(fc=GREEN, alpha=.75, label="Fiable : au moins 85 % des skieurs retrouvés et 85 % de détections justes"),
                       Patch(fc=ORANGE, alpha=.75, label="Indicatif : au moins 70 %"),
                       Patch(fc=RED, alpha=.75, label="Faible : moins de 70 %"),
                       Patch(fc="white", ec=INK, hatch="////", label="Pas assez de skieurs pour juger")],
              loc="upper center", bbox_to_anchor=(0.5, -0.005), ncol=4, frameon=False, fontsize=10.5)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"fiabilite_{ev.CAMERA[short]}.png"
    fig.savefig(path, dpi=100, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def main() -> None:
    gt = ev.load_gt()
    dets = json.loads((ev.CACHE / "yolo26n-tiles640x2.json").read_text(encoding="utf-8"))
    truth = q.truth_points()
    cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
    rel = json.loads(q.RELIABILITY.read_text(encoding="utf-8"))
    for short in ("ARC", "GRZ", "MTB"):
        print(draw(short, dets, gt, truth, cfg, rel))




# ---------------------------------------------------------------------------------------------------------------
# Whole-view maps (Romuald's ask): no zones, the image surface itself. Two panels per camera, numbers on the map.
BANDS = [(0.0, "#8e1b1b"), (0.50, "#d0532f"), (0.70, "#efa63b"), (0.85, "#8cc58a"), (0.95, "#2f8f5b")]
BAND_LABELS = ["moins de 50 %", "50 à 70 %", "70 à 85 %", "85 à 95 %", "95 % et plus"]
CELLS_X, CELLS_Y = 24, 5          # where the numbers are written
MIN_CELL_PEOPLE = 15


def all_points(short: str, dets: dict, gt: dict, truth: dict, cfg: dict):
    """Every true person and every detection of the day images, anywhere in the view (relative positions).

    Truth only exists where the annotators worked (the zones of ADR 0034, as visible in session B), so a
    detection counts for precision only there: elsewhere nobody can say whether it is right."""
    from flowview.zones import annotated_camera
    conf = cfg["conf"].get(ev.CAMERA[short], cfg["conf"]["default"])
    cam = annotated_camera(load_zones(ev.ZONES)[ev.CAMERA[short]])
    people, found, boxes, real, checked = [], [], [], [], []
    for f in sorted(truth):
        if not f.startswith(short) or gt[f]["moment"] not in ev.OPERATING:
            continue
        w, h = Image.open(ev.IMAGES / f).size
        ps = [p for p in truth[f] if p["label"] == "personne"]
        bs = [b for b in dets["images"][f] if b[4] >= conf]
        fo, us = q.match(ps, bs)
        people += [(p["foot_x"] / w, p["foot_y"] / h) for p in ps]
        found += fo
        boxes += [((b[0] + b[2]) / 2 / w, b[3] / h) for b in bs]
        real += us
        from flowview.zones import zone_of
        checked += [zone_of(((b[0] + b[2]) / 2, b[3]), cam, (w, h)) is not None for b in bs]
    keep = np.array(checked, bool)
    return (np.array(people), np.array(found, float), np.array(boxes)[keep], np.array(real, float)[keep])


def banded(v: np.ndarray, ok: np.ndarray) -> np.ndarray:
    rgba = np.zeros(v.shape + (4,))
    for i, (lo, colour) in enumerate(BANDS):
        hi = BANDS[i + 1][0] if i + 1 < len(BANDS) else 1.01
        rgba[ok & (v >= lo) & (v < hi)] = matplotlib.colors.to_rgba(colour, 0.62)
    return rgba


def draw_global(short: str, dets: dict, gt: dict, truth: dict, cfg: dict) -> Path:
    bg, _ = background(short, gt, truth)
    W, H = bg.size
    k = blur(SIGMA * W)
    people, found, boxes, real = all_points(short, dets, gt, truth, cfg)
    n_all, n_found = density(people, np.ones(len(people)), (H, W), k), density(people, found, (H, W), k)
    d_all, d_real = density(boxes, np.ones(len(boxes)), (H, W), k), density(boxes, real, (H, W), k)
    with np.errstate(invalid="ignore", divide="ignore"):
        maps = [("Part des skieurs retrouvés par le modèle", n_found / n_all, n_all >= MIN_WEIGHT, people, found),
                ("Part des détections qui sont de vrais skieurs", d_real / d_all, d_all >= MIN_WEIGHT, boxes, real)]
    fig_w = 18
    panel_h = fig_w * H / W
    fig, axes = plt.subplots(2, 1, figsize=(fig_w, 2 * panel_h + 2.6))
    for ax, (title, v, ok, xy, hit) in zip(axes, maps):
        ax.imshow(bg)
        ax.contourf(np.ma.masked_where(ok, np.ones((H, W))), levels=[0.5, 1.5], colors="none", hatches=["//"])
        ax.imshow(banded(v, ok))
        # one number per block of the image, where enough skiers were checked
        cx = np.minimum((xy[:, 0] * CELLS_X).astype(int), CELLS_X - 1) if len(xy) else np.array([], int)
        cy = np.minimum((xy[:, 1] * CELLS_Y).astype(int), CELLS_Y - 1) if len(xy) else np.array([], int)
        for i in range(CELLS_X):
            for j in range(CELLS_Y):
                sel = (cx == i) & (cy == j)
                n = int(sel.sum())
                if n >= MIN_CELL_PEOPLE:
                    ax.text((i + .5) * W / CELLS_X, (j + .5) * H / CELLS_Y, f"{hit[sel].mean() * 100:.0f}",
                            ha="center", va="center", fontsize=10, fontweight="bold", color="white",
                            path_effects=[pe.withStroke(linewidth=2.6, foreground=INK)])
        for i in range(1, CELLS_X):
            ax.axvline(i * W / CELLS_X, color="white", lw=0.3, alpha=0.35)
        for j in range(1, CELLS_Y):
            ax.axhline(j * H / CELLS_Y, color="white", lw=0.3, alpha=0.35)
        ax.set_axis_off()
        ax.set_title(f"{title} (en %, chiffre par case)", loc="left", fontsize=13, color=INK, pad=8)
    n = len(people)
    n_txt = f"{n:,}".replace(",", " ")
    n_img = len({f for f in truth if f.startswith(short) and gt[f]["moment"] in ev.OPERATING})
    fig.suptitle(f"{NAMES[short]} : qualité de la mesure sur toute l'image ({n_txt} skieurs vérifiés à la main, "
                 f"{n_img} images de jour)",
                 x=0.01, ha="left", fontsize=16, fontweight="bold", color=INK)
    fig.legend(handles=[Patch(fc=c, alpha=.8, label=l) for (_, c), l in zip(BANDS, BAND_LABELS)]
               + [Patch(fc="white", ec=INK, hatch="//", label="pas assez de skieurs vérifiés pour juger")],
               loc="lower center", ncol=6, frameon=False, fontsize=11)
    fig.tight_layout(rect=(0, 0.04, 1, 0.96))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"carte_globale_{ev.CAMERA[short]}.png"
    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)
    return path


def main_global() -> None:
    gt = ev.load_gt()
    dets = json.loads((ev.CACHE / "yolo26n-tiles640x2.json").read_text(encoding="utf-8"))
    truth = q.truth_points()
    cfg = json.loads(q.DETECTOR.read_text(encoding="utf-8"))
    for short in ("ARC", "GRZ", "MTB"):
        print(draw_global(short, dets, gt, truth, cfg))


if __name__ == "__main__":
    main_global() if "--global" in sys.argv else main()
