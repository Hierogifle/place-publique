"""Step 2 service: storage, missing images, alert rule, front and API (with a fake detector, no model)."""
import io
import os
import threading

import pytest
from PIL import Image

from app import create_app, db
from app.inference import annotate, count
from app.service import is_alert, measure, normal_of, series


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
    assert is_alert(30, 12) and not is_alert(16, 12)     # 1.5 x and at least 5 more
    assert not is_alert(3, 1)                            # 3 instead of 1 is not an alert
    assert not is_alert(None, 12) and not is_alert(30, None)


def test_series_keeps_gaps(tmp_path):
    con = db.connect(tmp_path / "c.sqlite")
    cid = db.add_camera(con, "x", "http://x/y.jpg")
    for i, total in enumerate([10, 10, 10, None, 40]):
        t = f"2026-01-10T09:0{i}:00+00:00"
        if total is None:
            db.add_measure(con, cid, "no_data", fetched_utc=t, error="timeout")
        else:
            db.add_measure(con, cid, "ok", total=total, counts={"personne": total}, fetched_utc=t)
    s = series(con, cid)
    assert [p["total"] for p in s] == [10, 10, 10, None, 40]
    assert s[3]["status"] == "no_data" and s[4]["normal"] == 10 and s[4]["alert"]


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
