"""Tests for counting zones."""
from pathlib import Path

from PIL import Image

from flowview import zones

CAMS = zones.load_zones(Path(__file__).parents[1] / "configs" / "zones_lesarcs.json")
SQUARE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]


def test_point_in_polygon():
    assert zones.point_in_polygon((5, 5), SQUARE)
    assert not zones.point_in_polygon((15, 5), SQUARE)


def test_first_zone_wins_and_outside_is_none():
    cam = {"image_size": [100, 100], "zones": [
        {"id": "A", "polygon": [[0, 0], [60, 0], [60, 100], [0, 100]]},
        {"id": "B", "polygon": [[40, 0], [100, 0], [100, 100], [40, 100]]}]}
    assert zones.zone_of((50, 50), cam, (100, 100)) == "A"
    assert zones.zone_of((80, 50), cam, (100, 100)) == "B"
    assert zones.zone_of((50, 50), cam, (200, 200)) == "A"     # polygons scale with the image
    cam["zones"] = cam["zones"][:1]
    assert zones.zone_of((80, 50), cam, (100, 100)) is None


def test_crop_greys_outside_the_zone():
    img = Image.new("RGB", (100, 100), (255, 0, 0))
    out = zones.crop_zone(img, [(20, 20), (80, 20), (20, 80)], margin=0)
    assert out.size == (60, 60)
    assert out.getpixel((2, 2)) == (255, 0, 0)        # inside the triangle
    assert out.getpixel((58, 58)) == zones.GREY        # outside


def test_mask_keeps_every_zone_and_greys_the_rest():
    img = Image.new("RGB", (100, 50), (0, 0, 255))
    out = zones.mask_outside(img, [[(0, 0), (20, 0), (20, 20), (0, 20)], [(60, 10), (90, 10), (90, 40), (60, 40)]])
    assert out.size == img.size
    assert out.getpixel((5, 5)) == (0, 0, 255)
    assert out.getpixel((70, 20)) == (0, 0, 255)
    assert out.getpixel((40, 40)) == zones.GREY


def test_zones_are_listed_smallest_first():
    for cam in CAMS.values():
        areas = [z["area_px"] for z in cam["zones"] if "area_px" in z]
        assert areas == sorted(areas)


def test_config_has_the_three_reference_cameras():
    assert set(CAMS) == {"arcabulle", "grizzly", "mont-blanc"}
    assert all(len(z["polygon"]) >= 3 for c in CAMS.values() for z in c["zones"])


def test_each_zone_serves_a_decision():
    """v3 (ADR 0034): 2 to 4 zones per camera, each answering an operator question; a zone may have several parts."""
    for cam in CAMS.values():
        ids = {z["id"] for z in cam["zones"]}
        assert 2 <= len(ids) <= 4
        assert all(z.get("decision") for z in cam["zones"])
        for zid in ids:
            assert len({(z["name"], z["decision"]) for z in cam["zones"] if z["id"] == zid}) == 1


def test_annotated_camera_keeps_last_part_of_each_zone():
    from flowview.zones import annotated_camera
    cam = {"image_size": [10, 10], "zones": [{"id": "A", "polygon": [[0, 0]]}, {"id": "B", "polygon": [[1, 1]]},
                                             {"id": "A", "polygon": [[2, 2]]}]}
    assert [z["polygon"] for z in annotated_camera(cam)["zones"]] == [[[1, 1]], [[2, 2]]]
