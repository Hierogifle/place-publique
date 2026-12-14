"""Tests for the pre-annotation helpers (no model needed)."""
from flowview import preannotate as pa


def test_tiles_cover_the_image_with_overlap():
    t = pa.tiles(3000, 1000, 1280, 0.25)
    assert t[0][:2] == (0, 0)
    assert max(x1 for _, _, x1, _ in t) == 3000 and max(y1 for _, _, _, y1 in t) == 1000
    assert all(x1 - x0 <= 1280 and y1 - y0 <= 1280 for x0, y0, x1, y1 in t)


def test_nms_merges_duplicates_from_overlapping_tiles():
    a = {"cls": 0, "conf": 0.9, "box": [0, 0, 10, 20]}
    b = {"cls": 0, "conf": 0.6, "box": [1, 0, 11, 20]}
    c = {"cls": 2, "conf": 0.5, "box": [1, 0, 11, 20]}
    assert pa.nms([a, b, c]) == [a, c]


def test_every_person_is_one_class():
    person = {"cls": pa.PERSON, "conf": 0.8, "box": [100, 100, 120, 160]}
    other = {"cls": 99, "conf": 0.5, "box": [95, 150, 125, 165]}    # not a class we count
    car = {"cls": 2, "conf": 0.7, "box": [500, 100, 560, 140]}
    labels = [d["label"] for d in pa.classify_people([person, other, car])]
    assert labels == ["personne", "voiture"]


def test_boxes_cut_by_an_inner_tile_edge_are_dropped():
    size = (3000, 1000)
    inner = (960, 0, 2240, 1000)          # a middle tile: left and right edges are inner edges
    assert pa.cut_by_tile([0, 100, 40, 200], inner, size)          # touches the inner left edge
    assert not pa.cut_by_tile([100, 100, 140, 200], inner, size)
    first = (0, 0, 1280, 1000)            # left edge is the image border
    assert not pa.cut_by_tile([0, 100, 40, 200], first, size)


def test_point_in_the_body_and_feet_on_the_ground():
    body, feet = pa.body_and_feet([100, 200, 120, 260], height=1000)
    assert body == (110, 230) and feet == (110, 260)
    assert pa.body_and_feet([0, 950, 10, 1010], height=1000)[1] == (5, 999)   # feet kept inside the image


def test_grey_tiles_are_skipped():
    from PIL import Image
    assert pa.mostly_grey(Image.new("RGB", (64, 64), pa.GREY))
    half = Image.new("RGB", (64, 64), pa.GREY)
    half.paste((255, 255, 255), (0, 0, 64, 32))
    assert not pa.mostly_grey(half)
