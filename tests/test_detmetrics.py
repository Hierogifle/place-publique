import numpy as np

from flowview import detmetrics as dm
from flowview.tune_usage import nms_keep, objective_value


def item(truth, ignore, dets, scores, in_zone):
    t = np.array(truth, float).reshape(-1, 4)
    d = np.array(dets, float).reshape(-1, 4)
    return {"file": "ARC-x", "truth": t, "ignore": np.array(ignore, bool), "dets": d,
            "scores": np.array(scores, float), "in_zone": np.array(in_zone, bool),
            "heights": t[:, 3] - t[:, 1], "det_heights": d[:, 3] - d[:, 1]}


def test_match_counts_tp_fp_and_ignores():
    x = item(truth=[[0, 0, 10, 20], [100, 0, 110, 20]], ignore=[False, True],
             dets=[[0, 0, 10, 20], [100, 0, 110, 20], [50, 0, 60, 20], [300, 0, 310, 20]],
             scores=[0.9, 0.8, 0.7, 0.6], in_zone=[True, False, True, False])
    m = dm.match(x, 0.5)
    assert m["tp"].tolist() == [True, False, False, False]
    # matched to an ignored box, or unmatched outside the zones: not counted at all
    assert m["kept"].tolist() == [True, False, True, False]
    r = dm.detection_metrics([x], lambda f: 0.0)
    assert r["précision"] == 0.5 and r["rappel"] == 1.0 and r["IoU moyen"] == 1.0


def test_conf_threshold_and_ap():
    x = item(truth=[[0, 0, 10, 20]], ignore=[False], dets=[[0, 0, 10, 20], [40, 0, 50, 20]],
             scores=[0.3, 0.9], in_zone=[True, True])
    assert dm.detection_metrics([x], lambda f: 0.5)["rappel"] == 0.0
    ap = dm.average_precision([x], (0.5,))[0.5]
    assert 0.49 < ap < 0.51            # the true box comes second: precision 1/2 at recall 1


def test_nms_keep_and_objective():
    b = np.array([[0, 0, 10, 10], [1, 0, 11, 10], [50, 50, 60, 60]], float)
    assert nms_keep(b, 0.5).tolist() == [True, False, True]
    assert nms_keep(b, 0.9).tolist() == [True, True, True]
    assert objective_value([0.1, 0.75, 0.05, 0.125, 0.25]) == 0.5
    assert objective_value([0.4, 0.75, 0.05, 0.125, 0.25]) > 1.5
