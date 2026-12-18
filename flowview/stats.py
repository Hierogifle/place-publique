"""Statistics for notebook 02 (step 1.9): agreement, uncertainty, tests and point matching, with numpy only.

Every p-value here comes from a permutation or from the normal approximation of a rank test, and every
interval from a bootstrap, so no extra package (scipy) is needed. Random draws take a seed: results repeat.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np

SEED = 20261215


def bootstrap_ci(values: Sequence, stat: Callable[[np.ndarray], float], n: int = 2000, level: float = 0.95,
                 seed: int = SEED) -> tuple[float, float, float]:
    """Statistic of the sample and its percentile bootstrap interval (images resampled with replacement).

    values: one item per image (a number, or a row such as (true, pred)); stat receives an array of them."""
    a = np.asarray(values, dtype=float)
    if len(a) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    draws = np.array([stat(a[rng.integers(0, len(a), len(a))]) for _ in range(n)])
    lo, hi = np.nanquantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return float(stat(a)), float(lo), float(hi)


def ranks(x: Sequence[float]) -> np.ndarray:
    """Ranks from 1, ties given their mean rank."""
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    r[order] = np.arange(1, len(x) + 1)
    for v in np.unique(x):
        tied = x == v
        if tied.sum() > 1:
            r[tied] = r[tied].mean()
    return r


def pearson(x: Sequence[float], y: Sequence[float]) -> float:
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 2 or x.std() == 0 or y.std() == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    return pearson(ranks(x), ranks(y))


def r2_identity(true: Sequence[float], pred: Sequence[float]) -> float:
    """R² of the line y = x: share of the variance of the true counts that the counted ones explain as they are,
    with no fitted slope or offset (a fitted R² would hide a systematic bias)."""
    t, p = np.asarray(true, float), np.asarray(pred, float)
    ss_tot = ((t - t.mean()) ** 2).sum()
    return float(1 - ((p - t) ** 2).sum() / ss_tot) if ss_tot else float("nan")


def bland_altman(true: Sequence[float], pred: Sequence[float], relative: bool = True) -> dict:
    """Bland-Altman agreement: differences against the mean of the two counts, bias and 95 % limits.

    relative: differences divided by the mean of the two counts, because the error grows with the crowd."""
    t, p = np.asarray(true, float), np.asarray(pred, float)
    mean = (t + p) / 2
    diff = (p - t) / np.where(mean > 0, mean, np.nan) if relative else p - t
    ok = ~np.isnan(diff)
    bias, sd = float(diff[ok].mean()), float(diff[ok].std(ddof=1))
    return {"mean": mean[ok], "diff": diff[ok], "bias": bias, "low": bias - 1.96 * sd, "high": bias + 1.96 * sd,
            "sd": sd, "n": int(ok.sum())}


def normal_sf(z: float) -> float:
    """P(Z > z) for a standard normal variable."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def wilcoxon(a: Sequence[float], b: Sequence[float]) -> dict:
    """Wilcoxon signed-rank test on paired samples (a - b), two-sided, normal approximation with tie correction.

    Zero differences are dropped (Wilcoxon's rule). Valid from about 20 non-zero pairs."""
    d = np.asarray(a, float) - np.asarray(b, float)
    d = d[d != 0]
    n = len(d)
    if n == 0:
        return {"n": 0, "w_plus": 0.0, "z": 0.0, "p": 1.0}
    r = ranks(np.abs(d))
    w_plus = float(r[d > 0].sum())
    mean = n * (n + 1) / 4
    _, counts = np.unique(np.abs(d), return_counts=True)
    var = n * (n + 1) * (2 * n + 1) / 24 - (counts ** 3 - counts).sum() / 48
    z = (w_plus - mean) / math.sqrt(var) if var > 0 else 0.0
    return {"n": n, "w_plus": w_plus, "z": z, "p": min(1.0, 2 * normal_sf(abs(z)))}


def kruskal_h(values: Sequence[float], groups: Sequence) -> float:
    """Kruskal-Wallis H statistic (no tie correction: it only feeds a permutation test)."""
    r = ranks(values)
    g = np.asarray(groups)
    n = len(r)
    return float(12 / (n * (n + 1)) * sum(r[g == k].sum() ** 2 / (g == k).sum() for k in np.unique(g)) - 3 * (n + 1))


def permutation_test(values: Sequence[float], groups: Sequence, n: int = 5000, seed: int = SEED) -> dict:
    """Do the groups differ? Kruskal-Wallis H, p-value by shuffling the group labels (no distribution assumed)."""
    v, g = np.asarray(values, float), np.asarray(groups)
    h = kruskal_h(v, g)
    rng = np.random.default_rng(seed)
    more = sum(kruskal_h(v, rng.permutation(g)) >= h - 1e-12 for _ in range(n))
    return {"h": h, "p": (more + 1) / (n + 1), "groups": len(np.unique(g)), "n": len(v)}


def hungarian(cost: np.ndarray) -> list[tuple[int, int]]:
    """Minimum-cost assignment on a rectangular cost matrix (Kuhn-Munkres with potentials, O(n² m)).

    Returns (row, column) pairs; every row is assigned when rows <= columns (transpose otherwise)."""
    cost = np.asarray(cost, float)
    if cost.size == 0:
        return []
    flip = cost.shape[0] > cost.shape[1]
    c = cost.T if flip else cost
    n, m = c.shape
    u, v = np.zeros(n + 1), np.zeros(m + 1)
    p, way = np.zeros(m + 1, int), np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = np.full(m + 1, np.inf), np.zeros(m + 1, bool)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], np.inf, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = c[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    pairs = [(p[j] - 1, j - 1) for j in range(1, m + 1) if p[j]]
    return sorted((b, a) if flip else (a, b) for a, b in pairs)


def radius(person: dict) -> float:
    """How far a detected foot may be from the true foot: max(8 px, 0.7 x the person's height), as quality.match."""
    return max(8.0, 0.7 * (person["box"][3] - person["box"][1]))


def match_optimal(people: list[dict], dets: list[Sequence[float]]) -> list[tuple[int, int, float]]:
    """One-to-one matching of true people and detections that keeps the most pairs, then the closest feet.

    A pair is allowed when the detected foot (bottom centre of the box) is within radius(person) of the true foot.
    The problem splits into connected groups of allowed pairs, each solved exactly by the Hungarian method.
    Returns (person index, detection index, distance in px)."""
    allowed: dict[int, dict[int, float]] = {}
    if not people or not len(dets):
        return []
    d = np.asarray([list(x)[:4] for x in dets], float)
    fx, fy = (d[:, 0] + d[:, 2]) / 2, d[:, 3]
    px = np.array([p["foot_x"] for p in people])
    py = np.array([p["foot_y"] for p in people])
    rad = np.array([radius(p) for p in people])
    dist = np.hypot(fx[None, :] - px[:, None], fy[None, :] - py[:, None])
    for i, j in zip(*np.nonzero(dist <= rad[:, None])):
        allowed.setdefault(int(i), {})[int(j)] = float(dist[i, j])
    det_of: dict[int, list[int]] = {}
    for i, js in allowed.items():
        for j in js:
            det_of.setdefault(j, []).append(i)
    out, seen = [], set()
    for start in allowed:
        if start in seen:
            continue
        rows, cols, todo = {start}, set(), [("p", start)]
        while todo:
            kind, k = todo.pop()
            nxt = allowed[k] if kind == "p" else det_of[k]
            for q in nxt:
                bag = cols if kind == "p" else rows
                if q not in bag:
                    bag.add(q)
                    todo.append(("d" if kind == "p" else "p", q))
        seen |= rows
        rl, cl = sorted(rows), sorted(cols)
        big = 1e6                    # a forbidden pair costs more than any set of allowed ones
        cost = np.array([[allowed[i][j] / radius(people[i]) if j in allowed[i] else big for j in cl] for i in rl])
        for a, b in hungarian(cost):
            if cost[a, b] < big:
                out.append((rl[a], cl[b], allowed[rl[a]][cl[b]]))
    return sorted(out)


def prf(tp: int, n_true: int, n_det: int) -> dict:
    """Precision, recall and F1 from matched pairs, true people and detections."""
    p = tp / n_det if n_det else float("nan")
    r = tp / n_true if n_true else float("nan")
    f = 2 * p * r / (p + r) if n_det and n_true and p + r else float("nan")
    return {"précision": p, "rappel": r, "F1": f, "vrais": n_true, "détections": n_det, "appariés": tp}


def holm(p: Sequence[float]) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values, in the order given."""
    p = np.asarray(p, float)
    order = np.argsort(p)
    adj = np.minimum(1, np.maximum.accumulate(p[order] * (len(p) - np.arange(len(p)))))
    out = np.empty_like(adj)
    out[order] = adj
    return out


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Intersection over union of every box of a (n x 4, x0 y0 x1 y1) with every box of b (m x 4)."""
    a, b = np.asarray(a, float).reshape(-1, 4), np.asarray(b, float).reshape(-1, 4)
    x0 = np.maximum(a[:, None, 0], b[None, :, 0])
    y0 = np.maximum(a[:, None, 1], b[None, :, 1])
    x1 = np.minimum(a[:, None, 2], b[None, :, 2])
    y1 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    area = lambda r: (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
    union = area(a)[:, None] + area(b)[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 0.0)


IOU_THRESHOLDS = tuple(round(0.5 + 0.05 * k, 2) for k in range(10))


def ap_flags(truth: np.ndarray, dets: np.ndarray, scores: np.ndarray, thr: float) -> tuple[np.ndarray, np.ndarray]:
    """One image: each detection's score and whether it is a true positive at this IoU threshold.

    Detections are taken by decreasing score; each matches the unmatched true box it overlaps most, if the IoU
    reaches the threshold. Within an image this does not depend on the other images, so images can be
    resampled without matching again (bootstrap)."""
    scores = np.asarray(scores, float)
    order = np.argsort(-scores, kind="stable")
    tp = np.zeros(len(scores), bool)
    if len(truth) and len(dets):
        iou = iou_matrix(truth, dets)
        taken = np.zeros(len(truth), bool)
        for j in order:
            col = np.where(taken, -1.0, iou[:, j])
            i = int(col.argmax())
            if col[i] >= thr:
                taken[i] = tp[j] = True
    return scores, tp


def ap_from_flags(flags: list[tuple[np.ndarray, np.ndarray]], n_true: int) -> float:
    """Area under the precision-recall curve of pooled detections, precision made non-increasing, sampled at
    101 recall points (as COCO)."""
    if not flags or n_true == 0:
        return float("nan")
    sc = np.concatenate([f[0] for f in flags])
    tp = np.concatenate([f[1] for f in flags])
    if not len(sc):
        return 0.0
    tp = tp[np.argsort(-sc, kind="stable")]
    ctp = np.cumsum(tp)
    recall = ctp / n_true
    precision = np.maximum.accumulate((ctp / np.arange(1, len(tp) + 1))[::-1])[::-1]
    idx = np.searchsorted(recall, np.linspace(0, 1, 101), side="left")
    return float(np.where(idx < len(precision), precision[np.minimum(idx, len(precision) - 1)], 0.0).mean())


def average_precision(images: list[tuple[np.ndarray, np.ndarray, np.ndarray]],
                      thresholds: Sequence[float] = IOU_THRESHOLDS) -> dict[float, float]:
    """COCO-style average precision of one class, for each IoU threshold.

    images: per image (true boxes n x 4, detected boxes m x 4, detection scores m)."""
    n_true = sum(len(t) for t, _, _ in images)
    return {thr: ap_from_flags([ap_flags(t, d, sc, thr) for t, d, sc in images], n_true) for thr in thresholds}


def bootstrap_ap(images: list[tuple[np.ndarray, np.ndarray, np.ndarray]], thr: float = 0.5, n: int = 2000,
                 level: float = 0.95, seed: int = SEED) -> tuple[float, float, float]:
    """AP at one IoU threshold with a confidence interval, resampling images."""
    flags = [ap_flags(t, d, sc, thr) for t, d, sc in images]
    counts = np.array([len(t) for t, _, _ in images])
    value = ap_from_flags(flags, int(counts.sum()))
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n):
        k = rng.integers(0, len(flags), len(flags))
        draws.append(ap_from_flags([flags[i] for i in k], int(counts[k].sum())))
    lo, hi = np.nanquantile(draws, [(1 - level) / 2, (1 + level) / 2])
    return value, float(lo), float(hi)
