"""Step 2 service: storage, missing images, alert rule, front and API (with a fake detector, no model)."""
import html
import io
import os
import threading

import numpy as np
import pytest
from PIL import Image

from app import create_app, db
from app.inference import annotate, count
from app.service import (
    day_kind,
    easter,
    is_alert,
    measure,
    normal_of,
    public_holidays,
    school_holidays,
    series,
    who_is_off,
)


class FakeDetector:
    def __init__(self, n=3):
        self.n = n

    def detect(self, img, camera=None):
        return [("personne", 0.9, [10 + 20 * i, 10, 20 + 20 * i, 40]) for i in range(self.n)] + \
               [("voiture", 0.8, [200, 10, 260, 40])]


def png(w=320, h=80):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 200, 200)).save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def app(tmp_path):
    return create_app({"DB": tmp_path / "t.sqlite", "MEDIA": tmp_path / "media", "DETECTOR": FakeDetector(),
                       "SCHEDULER": False, "ALLOW_LOCAL": True})


def test_no_data_is_never_zero(tmp_path):
    con = db.connect(tmp_path / "a.sqlite")
    cam = db.camera(con, db.add_camera(con, "x", "http://127.0.0.1:9/none.jpg"))
    m = measure(con, FakeDetector(), cam, tmp_path, retries=2, wait_s=0, allow_local=True)
    assert m["status"] == "no_data"
    row = db.last_measure(con, cam["id"])
    assert row["status"] == "no_data" and row["total"] is None and row["attempts"] == 2
    with pytest.raises(ValueError):
        db.add_measure(con, cam["id"], "no_data", total=0)


def test_measure_counts_and_keeps_the_image(tmp_path):
    import http.server

    body = png()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("X-Capture-Time", "2026-01-10T09:05:00+00:00")
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    con = db.connect(tmp_path / "b.sqlite")
    cid = db.add_camera(con, "x", f"http://127.0.0.1:{srv.server_port}/cam.jpg", classes=["personne", "voiture"])
    m = measure(con, FakeDetector(4), db.camera(con, cid), tmp_path, allow_local=True)
    srv.shutdown()
    assert m["status"] == "ok" and m["total"] == 4 and m["counts"] == {"personne": 4, "voiture": 1}
    assert (tmp_path / m["image"]).exists()
    assert db.last_measure(con, cid)["captured_utc"] == "2026-01-10T09:05:00+00:00"
    # the people are kept as boxes, in fractions of the image, and the image itself stays clean: the page draws them
    boxes = db.last_image(con, cid)["boxes"]
    assert len(boxes) == 5 and boxes[0] == [round(10 / 320, 4), round(10 / 80, 4), round(20 / 320, 4), 0.5, 0.9, None]
    assert boxes[4][-1] == "voiture"                          # another class counted: framed too, with its name
    assert Image.open(tmp_path / m["image"]).convert("L").getextrema() == (200, 200)


def test_viewer_source_gives_the_full_resolution_image_once(tmp_path, monkeypatch):
    from app import service

    asked = []

    def fake_get(url, allow_local):
        asked.append(url)
        if url.endswith("last-update?config=107"):
            return b'{"lastUpdate":"2026-12-16T13:22:00.000Z","origin":"bucket"}', None
        return png(), None

    monkeypatch.setattr(service, "_get", fake_get)
    viewer = "https://app.webcam-hd.com/api/webcam/les_arcs_tsd-mont-blanc/les-arcs_tsd-mont-blanc/last-update?config=107"
    url, stamp = service.resolve(viewer)
    assert url == ("https://skol-webcams-archives.s3.fr-par.scw.cloud/archives/les-arcs_tsd-mont-blanc/mega/"
                   "2026/12/16/les_arcs_tsd-mont-blanc-20261216T132200Z.jpg")
    assert stamp == "2026-12-16T13:22:00+00:00"
    assert service.resolve("https://example.org/cam.jpg") == ("https://example.org/cam.jpg", None)

    con = db.connect(tmp_path / "v.sqlite")
    cid = db.add_camera(con, "x", viewer)
    first = measure(con, FakeDetector(2), db.camera(con, cid), tmp_path)
    assert first["status"] == "ok" and db.last_measure(con, cid)["captured_utc"] == stamp
    asked.clear()
    again = measure(con, FakeDetector(2), db.camera(con, cid), tmp_path)
    assert again["status"] == "same_image" and asked == [viewer]     # same image: not downloaded, not stored
    assert len(db.measures(con, cid)) == 1


def test_a_doubled_image_gives_no_data_and_keeps_the_proof(tmp_path, monkeypatch):
    from app import service

    a = np.random.default_rng(0).integers(0, 256, (300, 1200)).astype(np.float32)
    doubled = a.copy()
    doubled[100:] = 0.5 * a[100:] + 0.5 * a[:-100]           # the scene again, 100 px lower and see-through
    clean, bad = (Image.fromarray(x.astype(np.uint8)).convert("RGB") for x in (a, doubled))
    received = iter([bad, clean])
    monkeypatch.setattr(service, "fetch", lambda *args, **kw: (img := next(received), None, 1, str(id(img))))
    con = db.connect(tmp_path / "g.sqlite")
    cam = db.camera(con, db.add_camera(con, "x", "https://example.org/cam.jpg"))

    first = measure(con, FakeDetector(3), cam, tmp_path)
    assert first["status"] == "no_data" and first["error"].startswith(service.REJECTED)
    assert db.last_measure(con, cam["id"])["total"] is None and (tmp_path / first["image"]).exists()
    assert measure(con, FakeDetector(3), cam, tmp_path)["status"] == "ok"


def test_only_a_panorama_can_be_called_badly_stitched():
    from flowview.integrity import is_doubled
    a = np.random.default_rng(0).integers(0, 256, (675, 1200)).astype(np.float32)        # one 16:9 shot
    a[200:] = 0.5 * a[200:] + 0.5 * a[:-200]                  # the same pattern as a doubled panorama
    assert is_doubled(Image.fromarray(a.astype(np.uint8))) == (False, 0.0, 0.0)          # SnowPark, 17/12 (ADR 0057)


def test_a_repeat_far_down_a_panorama_is_its_layout_not_a_copy():
    from flowview.integrity import is_doubled
    a = np.random.default_rng(0).integers(0, 256, (300, 1200)).astype(np.float32)
    near, far = a.copy(), a.copy()
    near[108:] = 0.5 * a[108:] + 0.5 * a[:-108]               # copy 36 % lower, as on MTB-40: a real double
    far[198:] = 0.5 * a[198:] + 0.5 * a[:-198]                # 66 % lower, where Arpette repeats its ridges (ADR 0052)
    assert is_doubled(Image.fromarray(near.astype(np.uint8)).convert("RGB"))[0]
    assert not is_doubled(Image.fromarray(far.astype(np.uint8)).convert("RGB"))[0]


def test_doubled_image_test_stays_cheap_on_a_tall_narrow_image():
    import time

    from flowview.integrity import ghost

    start = time.perf_counter()
    ghost(Image.new("L", (10, 100_000)))                      # would be 1200 x 12 000 px without the height cap
    assert time.perf_counter() - start < 2


def test_a_photo_is_counted_once_when_it_changes(tmp_path, monkeypatch):
    from app import service

    photos = [png(), png(), png(320, 81), png(320, 81)]       # published every 30 min, asked every 5 min
    monkeypatch.setattr(service, "_get", lambda url, allow_local: (photos.pop(0), None))
    con = db.connect(tmp_path / "s.sqlite")
    cam = db.camera(con, db.add_camera(con, "x", "https://example.org/cam.jpg"))
    got = [measure(con, FakeDetector(2), cam, tmp_path)["status"] for _ in range(4)]
    assert got == ["ok", "same_image", "ok", "same_image"] and len(db.measures(con, cam["id"])) == 2


def test_threads_share_the_database_without_losing_a_measure(tmp_path):
    con = db.connect(tmp_path / "t.sqlite")
    cid = db.add_camera(con, "x", "https://example.org/cam.jpg")
    errors = []

    def work():
        try:
            for _ in range(40):
                assert db.camera(con, cid)["classes"] == ["personne"]
                db.add_measure(con, cid, "ok", total=1, counts={"personne": 1}, zones={})
        except Exception as e:  # noqa: BLE001 - any failure in a thread is the bug
            errors.append(e)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and len(db.measures(con, cid, limit=1000)) == 320


def test_only_chosen_classes_are_counted():
    res = count(Image.new("RGB", (300, 60)), FakeDetector(2), ["personne"])
    assert res.counts == {"personne": 2}


def test_annotate_shows_the_image_as_it_is_unless_asked_to_blur():
    img = Image.new("RGB", (100, 60), (255, 255, 255))
    for x in range(10, 30, 2):
        for y in range(10, 50):
            img.putpixel((x, y), (0, 0, 0))
    box = [("personne", 0.9, [10, 10, 30, 50])]
    sharp = [annotate(img, box, frames=False).getpixel((x, 30))[0] for x in range(12, 28)]
    assert max(sharp) - min(sharp) > 200          # no blur by default (ADR 0046): the stripes stay sharp
    soft = [annotate(img, box, frames=False, blur=True).getpixel((x, 30))[0] for x in range(12, 28)]
    assert max(soft) - min(soft) < 150            # blur on request: the stripes are gone


def test_images_are_erased_after_a_day_and_the_counts_stay(tmp_path):
    from datetime import UTC, datetime, timedelta

    from app.service import purge_images
    con = db.connect(tmp_path / "r.sqlite")
    cid = db.add_camera(con, "x", "http://example.org/cam.jpg")
    now = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)
    old, recent = "old.jpg", "recent.jpg"
    for name in (old, recent, "infer_old.jpg"):
        (tmp_path / name).write_bytes(b"jpg")
    db.add_measure(con, cid, "ok", total=7, image=old, fetched_utc=(now - timedelta(hours=25)).isoformat(timespec="seconds"))
    db.add_measure(con, cid, "ok", total=9, image=recent, fetched_utc=(now - timedelta(hours=23)).isoformat(timespec="seconds"))
    stale = (now - timedelta(hours=30)).timestamp()
    os.utime(tmp_path / "infer_old.jpg", (stale, stale))
    assert purge_images(con, tmp_path, now=now) == 2
    assert not (tmp_path / old).exists() and not (tmp_path / "infer_old.jpg").exists() and (tmp_path / recent).exists()
    rows = db.measures(con, cid)
    assert [r["total"] for r in rows] == [7, 9]                    # the counts stay
    assert [r["image"] for r in rows] == [None, recent]


def test_alert_rule():
    assert normal_of([10, 12]) is None                   # not enough history
    assert normal_of([10, 12, 14]) == 12
    assert is_alert(30, 12, 5) and not is_alert(22, 12, 5)   # more than 2 standard deviations above (ADR 0058)
    assert not is_alert(4, 1, 1)                             # 4 instead of 1 is not an alert: under 5 people more
    assert not is_alert(None, 12, 5) and not is_alert(30, None, None)


def test_series_keeps_gaps(tmp_path):
    con = db.connect(tmp_path / "c.sqlite")
    cid = db.add_camera(con, "x", "http://x/y.jpg")
    for i, total in enumerate([10, 10, 10, None, 40]):
        t = f"2026-01-{12 + i}T09:00:00+00:00"                      # Monday 12 to Friday 16 January
        if total is None:
            db.add_measure(con, cid, "no_data", fetched_utc=t, error="timeout")
        else:
            db.add_measure(con, cid, "ok", total=total, counts={"personne": total}, fetched_utc=t)
    s = series(con, cid)
    assert [p["total"] for p in s] == [10, 10, 10, None, 40]
    assert s[3]["status"] == "no_data" and s[4]["normal"] == 10 and s[4]["alert"]


def test_holidays_and_kinds_of_day():
    from datetime import date
    assert [easter(y) for y in (2025, 2026, 2027)] == [date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28)]
    h = public_holidays(2027)
    assert len(h) == 11 and h[date(2027, 3, 29)] == "Lundi de Pâques" and h[date(2027, 5, 6)] == "Ascension"
    assert day_kind(date(2026, 12, 16)) == "semaine"      # a Wednesday
    assert day_kind(date(2026, 12, 12)) == "repos"        # a Saturday
    assert day_kind(date(2026, 11, 11)) == "repos"        # Armistice, a Wednesday outside school holidays
    assert day_kind(date(2026, 12, 25)) == "vacances"     # Christmas falls in the school holidays


def test_school_holidays_by_zone():
    from datetime import date
    assert school_holidays(date(2026, 12, 18)) == []                    # last day of class
    assert school_holidays(date(2026, 12, 19))[:3] == ["A", "B", "C"]   # Christmas holidays, every zone
    assert who_is_off(school_holidays(date(2026, 12, 21))) == \
        "zones A, B et C, Belgique francophone, Flandre, Pays-Bas et Angleterre"
    assert who_is_off(school_holidays(date(2027, 2, 9))) == "zone C et Flandre"
    assert school_holidays(date(2027, 3, 30)) == ["BE-NL", "UK"]                    # Easter abroad only
    assert day_kind(date(2027, 3, 30)) == "vacances"
    assert school_holidays(date(2027, 2, 15)) == ["A", "C", "NL-Z", "UK"]   # winter holidays are staggered
    assert school_holidays(date(2027, 3, 7)) == ["B", "BE-FR"] and school_holidays(date(2027, 3, 8)) == []
    assert day_kind(date(2027, 2, 9)) == "vacances"                     # a Tuesday, zone C off


def test_normal_compares_days_off_with_days_off(tmp_path):
    con = db.connect(tmp_path / "c.sqlite")
    cid = db.add_camera(con, "x", "http://x/y.jpg")
    # 10:00 local time (09:00 UTC in winter): working days with 10 people, days off with 40
    days = [("2027-01-04", 10), ("2027-01-05", 10), ("2027-01-06", 10),       # Monday to Wednesday
            ("2027-01-09", 40), ("2027-01-10", 40), ("2027-01-16", 40),       # Saturdays and a Sunday
            ("2027-01-17", 42), ("2027-01-18", 11)]                            # a Sunday, then a Monday
    for d, total in days:
        db.add_measure(con, cid, "ok", total=total, fetched_utc=f"{d}T09:00:00+00:00")
    s = series(con, cid)
    assert s[3]["normal"] == 10 and s[3]["basis"] == "tous"          # too few days off yet: all days
    assert s[6]["normal"] == 40 and s[6]["basis"] == "repos" and not s[6]["alert"]
    assert s[7]["normal"] == 10 and s[7]["basis"] == "semaine" and not s[7]["alert"]
    assert s[0]["holiday"] is None
    db.add_measure(con, cid, "ok", total=45, fetched_utc="2027-03-29T08:00:00+00:00")   # Easter Monday, 10:00 CEST
    assert series(con, cid)[-1]["holiday"] == "Lundi de Pâques"


def test_dashboard_names_the_kind_of_day(app, tmp_path):
    con = db.connect(tmp_path / "t.sqlite")
    cid = db.add_camera(con, "Grizzly", "http://127.0.0.1:9/cam.jpg")
    for d in ("2027-02-08", "2027-02-09", "2027-02-10", "2027-02-15"):      # zone C off, then zones A and C
        db.add_measure(con, cid, "ok", total=30, fetched_utc=f"{d}T09:00:00+00:00")
    page = html.unescape(app.test_client().get(f"/camera?cam={cid}").get_data(as_text=True))
    assert "Vacances scolaires : zones A et C, Pays-Bas et Angleterre" in page
    assert "Comparé aux autres jours de vacances scolaires, à la même heure" in page


def test_usual_level_is_smoothed_and_has_a_band():
    from datetime import date

    from app.service import usual, weighted_quantiles
    assert weighted_quantiles([1, 2, 3], [1, 1, 1], (0.5,)) == [2]
    assert weighted_quantiles([0, 10], [3, 1], (0.5,))[0] < 5               # the heavier value pulls the median
    # ten days with one measure at 10:00 (600 min): 10, 20, ..., 100
    days = {date(2027, 1, d): ([600], [10 * d]) for d in range(1, 11)}
    u = usual(days, 600)
    assert u["days"] == 10 and u["normal"] == 55                           # the mean of the days (ADR 0058)
    assert abs(u["sd"] - 30.28) < 0.01 and u["low"] == 0 and abs(u["high"] - 115.55) < 0.01   # mean + 2 sd
    assert usual(days, 600 + 31) is None                                   # nothing within 30 min
    assert usual({date(2027, 1, 1): ([600], [10]), date(2027, 1, 2): ([600], [10])}, 600) is None   # 2 days only
    # a day with many measures weighs as much as a day with one
    crowded = {date(2027, 1, 1): ([590, 595, 600, 605, 610], [100] * 5),
               date(2027, 1, 2): ([600], [10]), date(2027, 1, 3): ([600], [10])}
    assert round(usual(crowded, 600)["normal"], 6) == 40                             # (100 + 10 + 10) / 3
    # closer measures weigh more: 10 at the same minute, 90 twenty-five minutes away
    near = {date(2027, 1, d): ([600, 625], [10, 90]) for d in range(1, 4)}
    assert usual(near, 600)["normal"] < 50


def test_front_add_camera_and_api(app):
    c = app.test_client()
    assert "première caméra" in c.get("/").get_data(as_text=True)
    r = c.post("/cameras/new", data={"name": "Arcabulle", "url": "ftp://x", "interval_s": "60"})
    assert r.status_code == 400
    r = c.post("/cameras/new", data={"name": "Arcabulle", "url": "http://127.0.0.1:9/cam.jpg", "location": "Arc 1800",
                                      "classes": ["personne"], "interval_s": "60", "zones_key": "arcabulle"})
    assert r.status_code == 302
    page = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Arcabulle" in page and "Mesurer maintenant" in page
    cams = c.get("/api/cameras").get_json()
    assert cams[0]["zones_key"] == "arcabulle" and cams[0]["interval_s"] == 60
    r = c.post("/api/infer", data={"image": (io.BytesIO(png()), "a.png"), "classes": "personne,voiture"},
               content_type="multipart/form-data")
    j = r.get_json()
    assert j["counts"] == {"personne": 3, "voiture": 1} and j["image"].endswith(".jpg")
    assert c.post("/api/infer", data={}).status_code == 400


def test_local_and_private_sources_are_refused_by_default(tmp_path):
    from app.service import UnsafeURL, check_url
    for url in ("http://127.0.0.1:8790/cam.jpg", "http://localhost/x.jpg", "http://192.168.1.10/x.jpg",
                "http://169.254.169.254/latest/meta-data", "file:///etc/passwd", "ftp://example.org/x.jpg"):
        with pytest.raises(UnsafeURL):
            check_url(url, allow_local=False)
    check_url("http://127.0.0.1:8790/cam.jpg", allow_local=True)     # the local replay, when allowed
    con = db.connect(tmp_path / "d.sqlite")
    cam = db.camera(con, db.add_camera(con, "x", "http://127.0.0.1:9/none.jpg"))
    m = measure(con, FakeDetector(), cam, tmp_path, retries=1, wait_s=0, allow_local=False)
    assert m["status"] == "no_data" and "local or private" in m["error"]


def test_form_refuses_a_private_address(tmp_path):
    app = create_app({"DB": tmp_path / "f.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": FakeDetector(),
                      "SCHEDULER": False, "ALLOW_LOCAL": False})
    r = app.test_client().post("/cameras/new", data={"name": "x", "url": "http://10.0.0.5/cam.jpg", "interval_s": "60"})
    assert r.status_code == 400 and "adresse locale ou privée" in r.get_data(as_text=True)


def test_cross_site_posts_are_refused(app):
    c = app.test_client()
    data = {"name": "x", "url": "http://127.0.0.1:9/cam.jpg", "interval_s": "60"}
    assert c.post("/cameras/new", data=data, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/cameras/new", data=data, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/cameras/new", data=data, headers={"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"}
                  ).status_code == 302
    assert not [x for x in app.extensions["flowview"]["con"].execute("SELECT name FROM cameras") if x[0] != "x"]


def test_the_checked_address_is_the_one_used(monkeypatch):
    import app.service as svc
    calls = []

    class Conn:
        def __init__(self, host, port, timeout):
            calls.append(host)

        def request(self, *a, **k):
            raise OSError("stop here")

        def close(self):
            pass

    monkeypatch.setattr(svc.http.client, "HTTPConnection", Conn)
    monkeypatch.setattr(svc, "check_url", lambda url, allow_local: "93.184.215.14")
    with pytest.raises(OSError):
        svc._get("http://example.org/cam.jpg", allow_local=False)
    assert calls == ["93.184.215.14"]


def test_password_protects_everything_when_set(tmp_path):
    import base64
    app = create_app({"DB": tmp_path / "p.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": FakeDetector(),
                      "SCHEDULER": False, "PASSWORD": "test-only-value"})
    c = app.test_client()
    assert c.get("/").status_code == 401 and c.get("/api/cameras").status_code == 401
    bad = base64.b64encode(b"x:wrong").decode()
    assert c.get("/", headers={"Authorization": f"Basic {bad}"}).status_code == 401
    good = base64.b64encode(b"x:test-only-value").decode()
    assert c.get("/", headers={"Authorization": f"Basic {good}"}).status_code == 200


def test_threshold_depends_on_camera_and_hour():
    from datetime import datetime

    from app.inference import threshold
    cfg = {"conf": {"default": 0.25, "grizzly": 0.35}, "conf_off_hours": 0.4, "operating_hours": ["09:00", "16:30"]}
    assert threshold("grizzly", datetime(2026, 2, 1, 10, 0), cfg) == 0.35
    assert threshold("unknown", datetime(2026, 2, 1, 16, 29), cfg) == 0.25
    assert threshold("grizzly", datetime(2026, 2, 1, 16, 30), cfg) == 0.4
    assert threshold("grizzly", datetime(2026, 2, 1, 7, 0), cfg) == 0.4
    assert threshold("grizzly", None, cfg) == 0.35


def test_low_confidence_boxes_are_not_counted():
    res = count(Image.new("RGB", (300, 60)), FakeDetector(3), ["personne"], conf=0.99)
    assert res.counts["personne"] == 0


def test_people_in_a_removed_zone_are_not_counted():
    class OnSlopeAndAtStation:
        def detect(self, img, camera=None):
            w, h = img.size        # Grizzly at 1/10: G3 (removed) is the slope above, G1 the station area
            return [("personne", 0.9, [0.9 * w - 3, 0.30 * h - 10, 0.9 * w + 3, 0.30 * h]),
                    ("personne", 0.9, [0.9 * w - 3, 0.85 * h - 10, 0.9 * w + 3, 0.85 * h])]
    res = count(Image.new("RGB", (1200, 244)), OnSlopeAndAtStation(), ["personne"], "grizzly", conf=0.5)
    assert res.zones == {"GRZ-G1": 1}
    assert res.total == 1


def test_fewer_people_than_usual_is_said_too():
    from app.service import is_below
    assert is_below(5, 20, 3) and not is_below(15, 20, 3)    # more than 2 standard deviations below
    assert not is_below(0, 3, 1)                             # 0 instead of 3 is not worth a word
    assert not is_below(None, 12, 3) and not is_below(5, None, None)


def test_forecast_gives_the_usual_day_slot_by_slot(tmp_path):
    from datetime import date

    from app.service import forecast
    con = db.connect(tmp_path / "f.sqlite")
    cid = db.add_camera(con, "Grizzly", "http://127.0.0.1:9/cam.jpg")
    for d in ("2027-01-11", "2027-01-12", "2027-01-13"):                # three Mondays to Wednesdays, outside holidays
        for hour, n in ((9, 10), (11, 40), (14, 20)):                    # UTC; 10:00, 12:00 and 15:00 in Les Arcs
            db.add_measure(con, cid, "ok", total=n, fetched_utc=f"{d}T{hour:02d}:00:00+00:00")
    f = {x["m"]: x for x in forecast(con, cid, date(2027, 1, 14))}       # a Thursday
    assert f[12 * 60]["normal"] == 40 and f[12 * 60]["basis"] == "semaine" and f[12 * 60]["days"] == 3
    assert f[10 * 60]["normal"] == 10 and f[8 * 60]["normal"] is None    # nothing known before 9:30
    assert {m for m, x in f.items() if x["normal"] == 40} == set(range(11 * 60 + 30, 12 * 60 + 31, 15))   # the peak, ± 30 min


def test_home_is_the_station_in_3d_with_real_cameras(app):
    c = app.test_client()
    con = app.extensions["flowview"]["con"]
    cid = db.add_camera(con, "Grizzly", "http://127.0.0.1:9/cam.jpg", zones_key="grizzly")
    for d in ("2027-01-11", "2027-01-12", "2027-01-13"):
        db.add_measure(con, cid, "ok", total=20, fetched_utc=f"{d}T09:00:00+00:00")
    db.add_measure(con, cid, "ok", total=3, fetched_utc="2027-01-14T09:00:00+00:00",
                   boxes=[[0.1, 0.2, 0.15, 0.4, 0.8, "GRZ-G1"]])
    page = c.get("/").get_data(as_text=True)
    assert "station-data" in page and "js/station.js" in page and "arcs-data.js" in page
    site = c.get("/api/station").get_json()["sites"][0]
    assert site["kind"] == "cam" and site["lnglat"] == [6.792144, 45.548214] and site["lift"] == "Grizzly"
    assert site["state"] == "below" and site["total"] == 3 and site["normal"] == 20      # 3 instead of 20
    assert len(site["forecast"]) == 49 and site["forecast"][0]["m"] == 8 * 60           # every 15 min, 8:00 to 20:00
    assert "Station 3D" in c.get(f"/camera?cam={cid}").get_data(as_text=True)
    for word in ("Préparer", "Alerter", "Secteur", "Ajouter"):                         # removed on 17/12 (ADR 0057)
        assert word not in page
    zones = c.get("/api/zones/grizzly").get_json()["zones"]
    assert zones and all(0 <= x <= 1 and 0 <= y <= 1 for z in zones for part in z["parts"] for x, y in part)
    assert c.get("/api/zones/nowhere").status_code == 404


def test_the_cameras_page_lets_you_choose_any_camera_of_the_station(tmp_path):
    from app import create_app
    from app.live import Live
    from app.station import WEBCAMS
    con = db.connect(tmp_path / "s.sqlite")
    lives = [Live(con, None, source="rtsp://a/1", key="vagere", name="Vagère", tour=True),
             Live(con, None, source="rtsp://b/1", key="varet", name="Varet")]
    for lv in lives:
        lv.start = lambda: None
    app = create_app({"DB": tmp_path / "s.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": FakeDetector(),
                      "SCHEDULER": False, "STATION": True, "LIVES": lives})
    c = app.test_client()
    names = [cam["name"] for cam in db.cameras(con)]
    assert names == [w["name"] for w in WEBCAMS] and len(names) == 7                  # all 7 webcams, once
    old = db.add_camera(con, "Mont-Blanc", "https://www.trinum.com/ibox/FTPCam/les_arcs_tsd-mont-blanc.jpg")
    con.execute("UPDATE cameras SET url = 'https://old/grizzly.jpg' WHERE name = 'Grizzly'")
    con.commit()
    create_app({"DB": tmp_path / "s.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": FakeDetector(), "SCHEDULER": False,
                "STATION": True, "LIVES": lives})
    assert len(db.cameras(con)) == 8 and not db.camera(con, old)["active"]            # not twice; Mont-Blanc paused
    assert "last-update" in next(x for x in db.cameras(con) if x["name"] == "Grizzly")["url"]   # the player's address
    page = html.unescape(c.get("/camera").get_data(as_text=True))                      # the list, no camera forced
    assert all(f"/camera?cam={cam['id']}" in page for cam in db.cameras(con) if cam["name"] != "Mont-Blanc")
    assert "/live/vagere" in page and "/live/varet" in page and "Aiguille Rouge" in page and "Mont-Blanc" not in page
    assert "Ajouter" not in page
    assert c.get("/live/vagere/still.jpg").status_code == 404                         # no still before a frame
    lives[0].thumb = b"jpeg"
    r = c.get("/live/vagere/still.jpg")
    assert r.status_code == 200 and r.data == b"jpeg" and r.mimetype == "image/jpeg"
    site = next(s for s in c.get("/api/station").get_json()["sites"] if s["name"] == "Arpette")
    assert site["lnglat"] == [6.811082, 45.572518] and site["zones_key"] is None       # whole image counted


def test_an_uncalibrated_camera_needs_more_certainty_for_small_boxes():
    from app.inference import count

    class Peaks:
        def detect(self, img, camera=None):
            return [("personne", 0.85, [10, 10, 20, 70]),      # a skier near the camera, sure: kept
                    ("personne", 0.30, [30, 10, 40, 22]),      # a far rock, small and unsure: dropped
                    ("personne", 0.45, [50, 10, 55, 30]),      # small, fairly sure: still not enough
                    ("personne", 0.55, [60, 10, 64, 30]),      # small and sure: kept
                    ("personne", 0.30, [70, 0, 120, 79])]      # big but unsure (a rock edge): dropped

    img = Image.new("RGB", (200, 80))
    assert count(img, Peaks(), ["personne"], None, 0.25).counts["personne"] == 2          # Arpette, ADR 0058


def test_the_key_moments_of_the_day_come_from_the_lift_hours_read_on_lesarcs_com():
    from app.station import opening_hours
    h = opening_hours()
    assert h["station"]["first_lift"] == 9 * 60 and h["station"]["last_lift"] == 16 * 60 + 25
    assert h["station"]["slopes_closed"] == 17 * 60
    assert h["cameras"]["Grizzly"] == {"lift": "Grizzly", "open": 9 * 60, "last": 16 * 60 + 25}
    assert h["cameras"]["SnowPark"]["lift"] == "Snow Park"
    assert "Vanoise Express" not in h["cameras"]          # not on the lifts page: the station's hours apply


def test_a_new_model_is_plugged_in_by_the_settings_alone(tmp_path, monkeypatch):
    """A model trained on our labels (personne, then new classes): the settings name its weights, and its classes
    are counted, stored with their name, framed on the webcams and in the live video, with nothing else to change."""
    import sys
    import types
    import typing

    import numpy as np

    from app import inference, service
    from app.live import Live, draw_result

    class Boxes:
        def __init__(self, rows):
            self.xyxy, self.conf, self.cls = (types.SimpleNamespace(tolist=lambda c=c: c) for c in
                                              ([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]))

    class Model:                                   # what ultralytics.YOLO gives for weights trained on 3 classes
        names: typing.ClassVar[dict] = {0: "personne", 1: "dameuse", 2: "motoneige"}
        device = "cpu"

        def __init__(self, weights):
            self.weights = weights

        def predict(self, img, classes=None, **kw):
            rows = [([10, 10, 20, 40], 0.9, 0), ([100, 10, 160, 40], 0.7, 1), ([200, 10, 230, 30], 0.6, 2)]
            return [types.SimpleNamespace(boxes=Boxes([r for r in rows if classes is None or r[2] in classes]))]

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=Model))
    cfg = inference.settings() | {"weights": "models/new-3-classes.pt", "counted": ["personne", "dameuse", "motoneige"]}
    del cfg["classes"]                             # the model's own names are the labels
    monkeypatch.setattr(inference, "settings", lambda path=None, trained=True: cfg)
    det = inference.Detector(tile=0)
    assert det.labels == ["personne", "dameuse", "motoneige"] and det._model.weights == "models/new-3-classes.pt"
    assert inference.counted() == ["personne", "dameuse", "motoneige"]
    assert sorted(label for label, _, _ in det.detect(Image.new("RGB", (320, 80)))) == ["dameuse", "motoneige", "personne"]
    assert det.people(np.zeros((80, 320, 3), np.uint8)) == [(0.9, [10, 10, 20, 40])]   # the livecams follow people

    # a webcam counts the new classes too, and keeps their boxes with their name
    monkeypatch.setattr(service, "fetch", lambda *a, **k: (Image.new("RGB", (320, 80), (200, 200, 200)), None, 1, "s"))
    con = db.connect(tmp_path / "n.sqlite")
    cid = db.add_camera(con, "x", "http://example.com/cam.jpg")               # created for people only
    m = measure(con, det, db.camera(con, cid), tmp_path)
    assert m["counts"] == {"personne": 1, "dameuse": 1, "motoneige": 1} and m["total"] == 1
    assert [b[6:] for b in db.last_image(con, cid)["boxes"]] == [[], ["dameuse"], ["motoneige"]]

    # a livecam frames them in the video, dashed, as on the closest analysis
    live = Live(None, det, "rtsp://cam/1")
    people, others = live._detect(np.zeros((80, 320, 3), np.uint8))
    assert people == [(0.9, (10, 10, 20, 40))] and [o[0] for o in others] == ["dameuse", "motoneige"]
    frame = np.zeros((80, 320, 3), np.uint8)
    out = draw_result(frame, {"no": 1, "w": 320, "tracks": [], "others": others}, 1)
    assert out[10, 100:160].any() and not out[10, 100:160].all()             # a dashed top edge

    # a model without a 'personne' class cannot be plugged in by mistake
    Model.names = {0: "dameuse"}
    with pytest.raises(ValueError, match="personne"):
        _ = inference.Detector().labels


def test_machines_have_their_own_threshold_and_a_wider_pass(monkeypatch):
    """A near groomer is cut by every 640 px tile: the wide pass sees it whole. It counts outside the zones too, above
    its own threshold; people are still looked for only where a zone is."""
    import types
    import typing

    from app import inference

    groomer, skier, seen = (700, 100, 1500, 500), (100, 100, 120, 160), []

    class Model:
        names: typing.ClassVar[dict] = {0: "personne", 1: "dameuse", 2: "motoneige"}

        def predict(self, img, classes=None, imgsz=None, **kw):
            x0, y0 = img.origin
            seen.append((img.size[0], tuple(classes)))
            rows = []
            for (a, b, c, d), k, s in ((groomer, 1, 0.8), (groomer, 2, 0.6), (skier, 0, 0.9)):
                box = [max(a - x0, 0), max(b - y0, 0), min(c - x0, img.size[0]), min(d - y0, img.size[1])]
                if k in classes and box[2] > box[0] and box[3] > box[1]:
                    rows.append((box, s, k))
            col = lambda i: types.SimpleNamespace(tolist=lambda: [r[i] for r in rows])
            return [types.SimpleNamespace(boxes=types.SimpleNamespace(xyxy=col(0), conf=col(1), cls=col(2)))]

    class Panorama:                                              # an image whose crops remember where they come from
        width, height = size = (3200, 800)

        def crop(self, w):
            return types.SimpleNamespace(origin=w[:2], size=(w[2] - w[0], w[3] - w[1]))

    base = inference.settings() | {"counted": ["personne", "dameuse", "motoneige"]}
    del base["classes"]
    own = base | {"class_conf": {"dameuse": 0.75, "motoneige": 0.5}, "wide": {"tile": 1600, "imgsz": 1280}}
    labels = ["personne", "dameuse", "motoneige"]

    def result(cfg, zones_key=None):
        monkeypatch.setattr(inference, "settings", lambda path=None, trained=True: cfg)
        det = inference.Detector()
        det._model, det.ids = Model(), dict(Model.names)
        return inference.count(Panorama(), det, labels, zones_key)

    assert result(base).counts == {"personne": 1, "dameuse": 0, "motoneige": 0}          # cut by every tile
    assert result(own).counts == {"personne": 1, "dameuse": 1, "motoneige": 0}           # one object, one class
    assert result(own | {"class_conf": {"dameuse": 0.85, "motoneige": 0.85}}).counts["dameuse"] == 0
    zone = {"zones": []}
    monkeypatch.setattr(inference, "load_zones", lambda path: {"cam": zone})
    monkeypatch.setattr(inference, "without_removed", lambda cam: cam)
    monkeypatch.setattr(inference, "zone_bounds", lambda cam, size, margin=True: [])
    monkeypatch.setattr(inference, "touches", lambda w, bounds: False)
    monkeypatch.setattr(inference, "zone_of", lambda *a, **k: None)
    seen.clear()
    assert result(own, "cam").counts == {"personne": 0, "dameuse": 1, "motoneige": 0}    # outside every zone
    assert {k for _, k in seen} == {(1, 2)}                                              # people not looked for there


def test_machines_are_shown_on_the_pages(tmp_path):
    app = create_app({"DB": tmp_path / "m.sqlite", "MEDIA": tmp_path / "media", "SCHEDULER": False, "LIVES": []})
    con = app.extensions["flowview"]["con"]
    cid = db.add_camera(con, "SnowPark", "http://example.com/c.jpg")
    db.add_measure(con, cid, "ok", total=3, counts={"personne": 3, "dameuse": 2, "motoneige": 1})
    c = app.test_client()
    assert "2 dameuses, 1 motoneige" in c.get("/camera").text                                # the cards
    assert "et aussi 2 dameuses, 1 motoneige" in c.get(f"/camera?cam={cid}").text            # the camera's page


def test_our_model_is_used_only_where_its_weights_are(tmp_path, monkeypatch):
    """Without the weights file (a fresh clone, the public image) nothing changes; with it, the classes it has lost
    still come from the original model, only for a camera that counts them."""
    import json

    from app import inference

    weights, path = tmp_path / "ours.pt", tmp_path / "detector.json"
    base = inference.settings(trained=False)
    own = {"weights": str(weights), "classes": {"person": "personne", "dameuse": "dameuse"},
           "counted": ["personne", "dameuse"], "others": {"classes": {"car": "voiture"}}}
    path.write_text(json.dumps(base | {"trained": own}), encoding="utf-8")
    assert inference.settings(path, trained=True) == base
    weights.write_bytes(b"x")
    cfg = inference.settings(path, trained=True)
    assert cfg["weights"] == str(weights) and cfg["conf"] == base["conf"]
    assert inference._labels(cfg) == ["personne", "dameuse", "voiture"]                  # the form still offers cars

    calls = []
    monkeypatch.setattr(inference, "settings", lambda p=None, trained=True: cfg if trained else base)

    def detect(self, img, camera=None):
        calls.append(self.weights)
        return [("personne", 0.9, [0, 0, 5, 9])] + ([("voiture", 0.9, [20, 0, 40, 9])] if self.weights != str(weights) else [])

    monkeypatch.setattr(inference.Detector, "detect", detect)
    det, img = inference.Detector(), Image.new("RGB", (100, 50))
    assert inference.count(img, det, ["personne", "dameuse"]).counts == {"personne": 1, "dameuse": 0}
    assert calls == [str(weights)]                                                        # one model only
    assert inference.count(img, det, ["personne", "voiture"]).counts == {"personne": 1, "voiture": 1}
    assert inference.Detector(live=True).weights == base["weights"]                       # not measured on video


def test_the_coco_settings_keep_counting_as_before():
    from app import inference
    cfg = inference.settings(trained=False)
    coco = {0: "person", 1: "bicycle", 2: "car", 5: "bus", 7: "truck", 15: "cat", 16: "dog", 17: "horse"}
    assert inference.class_map(coco, cfg) == {0: "personne", 2: "voiture", 5: "bus", 7: "camion", 15: "animal",
                                              16: "animal", 17: "animal"}
    assert inference.counted(cfg) == ["personne"]                  # webcams count people only, as before
    live = inference.Detector(live=True)
    assert (live.tile, live.imgsz) == (0, 1920)                    # the livecams' settings come from the file too


def test_an_uncounted_camera_keeps_its_image_but_never_runs_the_detector(tmp_path, monkeypatch):
    """Vanoise Express films the valley from far away (Romuald, 18/12): its image is stored, no count, no false zero."""
    from PIL import Image as PILImage

    from app import db as appdb
    from app import service as svc

    con = appdb.connect(tmp_path / "t.db")
    cid = appdb.add_camera(con, "Vanoise Express", "https://example.org/cam.jpg", "Peisey", None)
    cam = next(c for c in appdb.cameras(con) if c["id"] == cid)
    img = PILImage.new("RGB", (64, 32), "white")
    monkeypatch.setattr(svc, "resolve", lambda url, allow_local=False: (url, None))
    monkeypatch.setattr(svc, "fetch", lambda *a, **k: (img, None, 1, "sha-1"))

    class NoDetector:
        def __call__(self, *a, **k):
            raise AssertionError("the detector must not run on an uncounted camera")

    res = svc.measure(con, NoDetector(), cam, tmp_path / "media")
    assert res["status"] == "no_data" and res["error"].startswith("Caméra non comptée")
    assert (tmp_path / "media" / res["image"]).exists()
    assert appdb.last_measure(con, cid)["total"] is None
