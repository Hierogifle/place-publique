"""Zone status rule (ADR 0042), its writing into the zones file, and the service configuration lookup (ADR 0045)."""
import json
from pathlib import Path

import pytest

from flowview import evaluate as ev
from flowview import study


def test_status_rule_follows_adr_0042():
    assert study.status_of(0.09, 0.10, 0.92, 54) == "comptée"
    assert study.status_of(0.17, -0.18, 0.73, 48) == "tendance"        # A3 with YOLO26s: error fine, bias too large
    assert study.status_of(0.29, -0.27, 0.63, 45) == "tendance"
    assert study.status_of(0.40, 0.00, 0.90, 20) == "retirée"
    # fewer than 10 busy images: bias and share found decide
    assert study.status_of(0.25, 2.12, 0.35, 1) == "retirée"
    assert study.status_of(None, 0.05, 0.90, 3) == "comptée"
    assert study.status_of(None, 0.30, 0.75, 3) == "tendance"


def test_write_status_changes_only_the_measured_lines(tmp_path):
    original = (
        '{\n "version": "3.2",\n "cameras": {\n  "arcabulle": {\n   "zones": [\n'
        '    {\n     "id": "ARC-A3",\n     "polygon": [[1, 2], [3, 4], [5, 6]],\n'
        '     "status": "comptée",\n     "measured": {"median_error": 0.12, "bias": -0.07, "people": 1275}\n    },\n'
        '    {\n     "id": "ARC-A1",\n     "polygon": [[7, 8], [9, 10], [11, 12]],\n'
        '     "status": "comptée",\n     "measured": {"median_error": 0.14, "bias": 0.13, "people": 8120}\n    }\n'
        '   ]\n  }\n }\n}\n')
    path = tmp_path / "zones.json"
    path.write_text(original, encoding="utf-8")
    res = {"ARC-A3": {"status": "tendance", "median_error": 0.174, "bias": -0.184, "people": 1273}}
    study.write_status(res, "yolo26s-tiles640x2", path)
    before, after = original.splitlines(), path.read_text(encoding="utf-8").splitlines()
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert len(before) == len(after) and len(changed) == 2           # status and measured of A3, nothing else
    zones = json.loads(path.read_text(encoding="utf-8"))["cameras"]["arcabulle"]["zones"]
    assert zones[0]["status"] == "tendance" and zones[0]["measured"]["model"] == "yolo26s-tiles640x2"
    assert zones[1]["status"] == "comptée" and zones[1]["measured"]["people"] == 8120


def test_service_config_names_the_evaluated_cache():
    cfg = json.loads(Path("configs/detector.json").read_text(encoding="utf-8"))
    assert ev.service_config(cfg) == "yolo26s-tiles640x2"
    assert ev.service_config(cfg | {"weights": "models/yolo26n.pt"}) == "yolo26n-tiles640x2"
    with pytest.raises(KeyError):
        ev.service_config(cfg | {"tile": 320})
