"""Tests for the statistics of notebook 02 (values checked by hand or against textbook examples)."""
import itertools
import math

import numpy as np
import pytest

from flowview import stats


def test_ranks_give_ties_their_mean_rank():
    assert list(stats.ranks([10, 20, 20, 5])) == [2, 3.5, 3.5, 1]


def test_correlations():
    x = [1, 2, 3, 4, 5]
    assert stats.pearson(x, [2, 4, 6, 8, 10]) == pytest.approx(1)
    assert stats.spearman(x, [1, 4, 9, 16, 100]) == pytest.approx(1)      # monotone, not linear
    assert stats.pearson(x, [1, 4, 9, 16, 100]) < 1


def test_r2_identity_penalises_a_bias_that_a_fitted_line_would_hide():
    true = np.array([10, 20, 30, 40])
    assert stats.r2_identity(true, true) == 1
    assert stats.pearson(true, true * 0.5) == pytest.approx(1)              # perfectly correlated...
    assert stats.r2_identity(true, true * 0.5) < 0.5                         # ...but half the count


def test_bland_altman_relative_bias_and_limits():
    ba = stats.bland_altman([10, 20, 40], [11, 22, 44])
    assert ba["bias"] == pytest.approx(2 / 21)                               # +10 % on the mean of the pair
    assert ba["sd"] == pytest.approx(0, abs=1e-12)
    assert ba["low"] == pytest.approx(ba["high"])


def test_bootstrap_interval_contains_the_statistic_and_repeats():
    v = np.arange(100.0)
    s, lo, hi = stats.bootstrap_ci(v, np.median)
    assert lo < s < hi
    assert stats.bootstrap_ci(v, np.median) == (s, lo, hi)                   # same seed, same interval


def test_wilcoxon_matches_the_textbook_example():
    # Wilcoxon (1945) style example: 10 pairs, no ties; W+ by hand
    a = np.array([125, 115, 130, 140, 140, 115, 140, 125, 140, 135])
    b = np.array([110, 122, 125, 120, 140, 124, 123, 137, 135, 145])
    r = stats.wilcoxon(a, b)
    assert r["n"] == 9                                                       # the zero difference is dropped
    assert r["w_plus"] == 27
    assert 0.5 < r["p"] < 0.7                                                # exact two-sided p = 0.633


def test_wilcoxon_sees_a_systematic_shift():
    rng = np.random.default_rng(0)
    a = rng.normal(size=60)
    assert stats.wilcoxon(a + 1, a + rng.normal(0, 0.1, 60))["p"] < 1e-6


def test_permutation_test():
    rng = np.random.default_rng(1)
    same = stats.permutation_test(rng.normal(size=60), ["a", "b", "c"] * 20, n=500)
    apart = stats.permutation_test(np.r_[rng.normal(size=20), rng.normal(3, 1, 20)], ["a"] * 20 + ["b"] * 20, n=500)
    assert same["p"] > 0.05
    assert apart["p"] < 0.01


def test_hungarian_finds_the_optimum_of_small_matrices():
    rng = np.random.default_rng(2)
    for shape in ((3, 3), (3, 5), (5, 3), (4, 4)):
        c = rng.random(shape)
        pairs = stats.hungarian(c)
        assert len(pairs) == min(shape)
        t = c if shape[0] <= shape[1] else c.T                                # rows <= columns
        best = min(sum(t[i, j] for i, j in enumerate(cols)) for cols in itertools.permutations(range(t.shape[1]), t.shape[0]))
        assert sum(c[i, j] for i, j in pairs) == pytest.approx(best)


def person(x, y, h=20):
    return {"foot_x": x, "foot_y": y, "box": [x - 5, y - h, x + 5, y]}


def test_optimal_matching_keeps_more_pairs_than_greedy():
    # greedy pairs B with the closest detection d1 and leaves A alone; the optimum pairs A-d1 and B-d2
    people = [person(0, 0), person(10, 0)]
    dets = [[3, -20, 9, 0, 0.9], [19, -20, 25, 0, 0.9]]                    # feet at x = 6 and x = 22
    pairs = stats.match_optimal(people, dets)
    assert [(i, j) for i, j, _ in pairs] == [(0, 0), (1, 1)]
    assert all(d <= stats.radius(people[i]) for i, _, d in pairs)


def test_matching_respects_the_radius():
    assert stats.match_optimal([person(0, 0, h=10)], [[95, -10, 105, 0, 0.9]]) == []


def test_prf():
    r = stats.prf(8, 10, 16)
    assert (r["précision"], r["rappel"]) == (0.5, 0.8)
    assert r["F1"] == pytest.approx(2 * 0.4 / 1.3)
    assert math.isnan(stats.prf(0, 0, 3)["rappel"])


def test_iou():
    m = stats.iou_matrix([[0, 0, 10, 10]], [[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30]])
    assert m[0].tolist() == pytest.approx([1, 50 / 150, 0])


def test_average_precision():
    t = np.array([[0, 0, 10, 10], [20, 0, 30, 10]])
    perfect = stats.average_precision([(t, t, np.array([.9, .8]))], (0.5,))
    assert perfect[0.5] == pytest.approx(1)
    # a confident false box ranked first, then the two true ones: precision 1/2 then 2/3 -> AP = 2/3 on the grid
    d = np.array([[50, 50, 60, 60], [0, 0, 10, 10], [20, 0, 30, 10]])
    ap = stats.average_precision([(t, d, np.array([.95, .9, .8]))], (0.5,))
    assert ap[0.5] == pytest.approx(2 / 3, abs=0.01)
    # a box shifted by 4 px (IoU 0.43) is right at IoU 0.3 and wrong at 0.5
    shifted = stats.average_precision([(t[:1], np.array([[4, 0, 14, 10]]), np.array([.9]))], (0.3, 0.5))
    assert shifted[0.3] == pytest.approx(1) and shifted[0.5] == 0


def test_bootstrap_ap_brackets_the_value():
    rng = np.random.default_rng(0)
    imgs = []
    for _ in range(20):
        t = rng.uniform(0, 100, (5, 2))
        t = np.hstack([t, t + 10])
        d = np.vstack([t[:4] + rng.normal(0, 1, (4, 4)), [[200, 200, 210, 210]]])
        imgs.append((t, d, rng.uniform(0.1, 1, 5)))
    v, lo, hi = stats.bootstrap_ap(imgs, n=200)
    assert lo <= v <= hi and 0 < v < 1


def test_holm_keeps_the_order():
    # textbook case: sorted 0.01, 0.02, 0.04 with m = 3 -> 0.03, 0.04, 0.04
    assert stats.holm([0.04, 0.01, 0.02]).tolist() == pytest.approx([0.04, 0.03, 0.04])
