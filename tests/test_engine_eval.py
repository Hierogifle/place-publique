"""The counting rules of the machine judgement."""
from flowview import engine_eval as ee

GROOMER = {"id": "D1", "label": "dameuse", "box": [100, 100, 300, 200]}
SLED = {"id": "M1", "label": "motoneige", "box": [500, 100, 560, 140]}


def test_found_missed_and_false():
    gt = {"a": {"camera": "x", "boxes": [GROOMER, SLED], "ignored": []},
          "b": {"camera": "x", "boxes": [], "ignored": []}}
    dets = {"a": [("dameuse", 0.9, [105, 100, 300, 200]), ("dameuse", 0.8, [100, 100, 180, 200])],
            "b": [("motoneige", 0.6, [0, 0, 50, 50])]}
    d = ee.score(gt, dets, "dameuse", 0.5)
    assert (d["engins"], d["trouvés"], d["fausses alertes"], d["images avec fausse alerte"]) == (1, 1, 1, 1)
    m = ee.score(gt, dets, "motoneige", 0.5)
    assert (m["engins"], m["trouvés"], m["fausses alertes"], m["F1"]) == (1, 0, 1, 0.0)
    assert ee.score(gt, dets, "motoneige", 0.7)["fausses alertes"] == 0


def test_one_object_keeps_one_class_across_passes():
    raw = {"640": [["motoneige", 0.4, [100, 100, 300, 200]]], "1600": [["dameuse", 0.8, [102, 100, 300, 200]]]}
    assert [d[0] for d in ee.merged(raw, ("640", "1600"))] == ["dameuse"]
    assert [d[0] for d in ee.merged(raw, ("640",))] == ["motoneige"]


def test_an_ignored_zone_counts_for_nothing():
    item = {"boxes": [], "ignored": [[0, 0, 60, 60]]}
    assert ee.match(item, [("motoneige", 0.9, [0, 0, 50, 50])], "motoneige", 0.5) == ({}, [])
    assert len(ee.match(item, [("motoneige", 0.9, [200, 0, 250, 50])], "motoneige", 0.5)[1]) == 1
