"""FlowView service (step 2): Flask front, inference API, SQLite storage and the measure scheduler.

Run:  python -m app            (http://127.0.0.1:5000)
"""
from __future__ import annotations

import hmac
import io
import os
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from PIL import Image

from app import db
from app.inference import CLASSES, Detector, annotate, count
from app.live import TAB_FPS, TAB_MAX_BYTES, Live, from_env
from app.service import (
    ALLOW_LOCAL,
    LOCAL_TZ,
    Scheduler,
    UnsafeURL,
    check_url,
    forecast,
    measure,
    purge_images,
    series,
)
from app.station import RETIRED, opening_hours, station, sync_webcams, zones_for_page
from flowview.zones import load_zones

ZONES_FILE = Path("configs/zones_lesarcs.json")


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    data = Path(os.environ.get("FLOWVIEW_DATA", "data/app"))
    app.config.update(DB=data / "flowview.sqlite", MEDIA=data / "media", DETECTOR=None, SCHEDULER=True,
                      ALLOW_LOCAL=ALLOW_LOCAL)
    app.config.update(config or {})
    app.config.setdefault("STATION", app.config["SCHEDULER"])     # the service follows every camera of the station
    Path(app.config["MEDIA"]).mkdir(parents=True, exist_ok=True)
    con = db.connect(app.config["DB"])
    detector = app.config["DETECTOR"] or Detector()
    media = Path(app.config["MEDIA"]).resolve()     # send_from_directory resolves relative paths from app/
    allow_local = app.config["ALLOW_LOCAL"]
    purge_images(con, media)                         # images older than a day go, even if every camera is paused
    if app.config["STATION"]:
        sync_webcams(con)                            # the 7 webcams the station lists (ADR 0057)
    sched = Scheduler(con, detector, media, allow_local) if app.config["SCHEDULER"] else None
    if sched:
        sched.start()
    zone_keys = list(load_zones(ZONES_FILE))

    def zone_info(zones_key: str | None) -> list[dict]:
        """Zones of a camera for the dashboard: short id, name and measured status (ADR 0042), one row per id."""
        cam = load_zones(ZONES_FILE).get(zones_key) if zones_key else None
        rows: dict[str, dict] = {}
        for z in (cam or {}).get("zones", []):
            rows.setdefault(z["id"], {"id": z["id"], "short": z["id"].split("-")[-1], "name": z["name"],
                                      "status": z.get("status", "comptée"),
                                      "bias": (z.get("measured") or {}).get("bias")})
        return sorted(rows.values(), key=lambda r: r["short"])

    password = app.config.get("PASSWORD", os.environ.get("FLOWVIEW_PASSWORD", ""))

    @app.before_request
    def require_password():
        """With FLOWVIEW_PASSWORD set, every page and API call asks for it (HTTP Basic, any user name).

        Without it the service must stay reachable from this machine only (docker-compose publishes on 127.0.0.1)."""
        if not password:
            return
        auth = request.authorization
        if not auth or not hmac.compare_digest((auth.password or "").encode(), password.encode()):
            return Response("Mot de passe requis.", 401, {"WWW-Authenticate": 'Basic realm="FlowView", charset="UTF-8"'})

    @app.before_request
    def refuse_cross_site_posts():
        """CSRF: a page from another site must not drive this service through the user's browser.

        Browsers send Sec-Fetch-Site and Origin on a POST; tools such as curl send neither and stay allowed."""
        if request.method != "POST":
            return
        site = request.headers.get("Sec-Fetch-Site")
        if site and site not in ("same-origin", "none"):
            abort(403)
        origin = request.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).netloc != request.host:
            abort(403)
        return

    def overview() -> list[dict]:
        """Every camera with its series, last measure and state, sorted for the logbook."""
        out = []
        for c in db.cameras(con):
            if c["name"] in RETIRED:                 # gone from the station's list (ADR 0057): history kept, not shown
                continue
            s = series(con, c["id"], limit=300)
            last = s[-1] if s else None
            shot = db.last_image(con, c["id"])
            state = "empty" if not last else "no_data" if last["status"] == "no_data" else \
                "alert" if last["alert"] else "below" if last["below"] else "ok"
            out.append(c | {"series": s, "last": last, "shot": shot, "state": state, "zinfo": zone_info(c["zones_key"])})
        order = {"alert": 0, "below": 1, "no_data": 2, "ok": 3, "empty": 4}
        return sorted(out, key=lambda c: (order[c["state"]], c["name"]))

    @app.template_filter("machines")
    def machines(counts: dict | None) -> str:
        """The classes other than people in a measure: "2 dameuses, 1 motoneige" (station.js has the same rule)."""
        plural = {"animal": "animaux", "bus": "bus"}
        return ", ".join(f"{n} {k if n == 1 else plural.get(k, k + 's')}" for k, n in (counts or {}).items()
                         if k != "personne" and n)

    @app.template_filter("local")
    def local(ts: str | None, fmt: str = "%H:%M") -> str:
        if not ts:
            return ""
        t = datetime.fromisoformat(ts)
        return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(LOCAL_TZ).strftime(fmt)

    @app.get("/camera")
    def dashboard():
        """Without ?cam: every camera of the station, to choose one (ADR 0057). With it: that webcam's page."""
        cams = overview()
        chosen = request.args.get("cam", type=int)
        cam = next((c for c in cams if c["id"] == chosen), None)
        if cam is None:
            if not cams and not any(lv.configured for lv in lives):
                return render_template("empty.html")
            return render_template("cameras.html", now=datetime.now(LOCAL_TZ), data=station(con, cams, lives))
        return render_template("dashboard.html", cams=cams, cam=cam, now=datetime.now(LOCAL_TZ), hours=opening_hours(),
                               n_alert=sum(c["state"] == "alert" for c in cams),
                               n_below=sum(c["state"] == "below" for c in cams),
                               n_mute=sum(c["state"] == "no_data" for c in cams))

    @app.route("/cameras/new", methods=["GET", "POST"])
    def new_camera():
        if request.method == "GET":
            return render_template("camera_form.html", classes=CLASSES, zone_keys=zone_keys, error=None, form={})
        f = request.form
        name, url, location = f.get("name", "").strip(), f.get("url", "").strip(), f.get("location", "").strip()
        classes = [c for c in f.getlist("classes") if c in CLASSES] or ["personne"]
        interval = f.get("interval_s", type=int) or 300
        zones_key = f.get("zones_key") if f.get("zones_key") in zone_keys else None
        error = None
        if not name or not 5 <= interval <= 86400:
            error = "Il faut un nom et un intervalle de 5 s à 24 h."
        else:
            try:
                check_url(url, allow_local)
            except UnsafeURL:
                error = "L'adresse doit être en http(s) et pointer vers un serveur public (pas une adresse locale ou privée)."
        if error:
            return render_template("camera_form.html", classes=CLASSES, zone_keys=zone_keys, form=f, error=error), 400
        cam_id = db.add_camera(con, name, url, location, zones_key, classes, interval)
        if sched:
            sched.sync()
        return redirect(url_for("dashboard", cam=cam_id))

    @app.post("/cameras/<int:cam_id>/active")
    def toggle(cam_id: int):
        cam = db.camera(con, cam_id) or abort(404)
        db.set_active(con, cam_id, not cam["active"])
        if sched:
            sched.sync()
        return redirect(url_for("dashboard", cam=cam_id))

    @app.post("/cameras/<int:cam_id>/measure")
    def measure_now(cam_id: int):
        cam = db.camera(con, cam_id) or abort(404)
        measure(con, detector, cam, media, allow_local=allow_local)
        return redirect(url_for("dashboard", cam=cam_id))

    @app.get("/media/<path:name>")
    def media_file(name: str):
        return send_from_directory(media, name)

    @app.get("/api/cameras")
    def api_cameras():
        return jsonify([{k: c[k] for k in ("id", "name", "location", "url", "zones_key", "classes", "interval_s",
                                            "active", "state", "last")} for c in overview()])

    @app.get("/api/zones/<key>")
    def api_zones(key: str):
        cam = load_zones(ZONES_FILE).get(key) or abort(404)
        return jsonify(zones=zones_for_page(cam))

    @app.get("/api/cameras/<int:cam_id>/forecast")
    def api_forecast(cam_id: int):
        db.camera(con, cam_id) or abort(404)
        return jsonify(forecast(con, cam_id, datetime.now(LOCAL_TZ).date()))

    @app.get("/api/cameras/<int:cam_id>/series")
    def api_series(cam_id: int):
        db.camera(con, cam_id) or abort(404)
        limit = min(max(request.args.get("limit", 300, type=int), 1), 1000)    # each point costs a normal
        return jsonify(series(con, cam_id, limit=limit))

    @app.post("/api/infer")
    def api_infer():
        """Image in (file field `image`), counts per class and per zone plus the annotated image out."""
        f = request.files.get("image")
        if not f:
            return jsonify(error="send an image in the `image` field"), 400
        try:
            img = Image.open(io.BytesIO(f.read()))
            img.load()
        except Exception:  # noqa: BLE001 - any decoding failure means "not an image"
            return jsonify(error="not a readable image"), 400
        classes = [c for c in request.form.get("classes", "personne").split(",") if c in CLASSES] or ["personne"]
        zones_key = request.form.get("zones_key") if request.form.get("zones_key") in zone_keys else None
        res = count(img.convert("RGB"), detector, classes, zones_key)
        name = f"infer_{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')}.jpg"
        annotate(img, res.boxes).save(media / name, quality=85)
        purge_images(con, media)
        return jsonify(counts=res.counts, zones=res.zones, total=res.total,
                       image=url_for("media_file", name=name, _external=True))

    # live mode (ADR 0049, 0054): its own detector, so that a video never holds up the measures of the cameras.
    # The whole frame at its own size: a livecam shows people large enough, and it keeps up with the video.
    lives = app.config.get("LIVES") or ([app.config["LIVE"]] if app.config.get("LIVE") else None)
    if lives is None:
        live_detector = app.config["DETECTOR"] or Detector(live=True)      # settings `live` of configs/detector.json
        views_dir = Path(app.config["DB"]).parent / "views"     # the views each touring livecam stops on (ADR 0056)
        lives = [Live.of(con, live_detector, cam, views_dir) for cam in from_env(scheduled=bool(sched))] or \
            [Live(con, None, "")]
    by_key = {lv.key: lv for lv in lives}

    def pick(key: str | None) -> Live:
        if key is None:
            return lives[0]
        return by_key.get(key) or abort(404)

    if sched:
        for lv in lives:
            lv.start()                               # counts from the start, not from the first visit

    @app.get("/live", defaults={"key": None})
    @app.get("/live/<key>")
    def live_page(key):
        live = pick(key)
        live.start()
        return render_template("live.html", live=live, lives=[lv for lv in lives if lv.configured],
                               now=datetime.now(LOCAL_TZ), state=live.snapshot(), tab_fps=TAB_FPS,
                               minutes=db.live_minutes(con, live.store) if live.configured else [])

    @app.get("/live/stream", defaults={"key": None})
    @app.get("/live/<key>/stream")
    def live_stream(key):
        live = pick(key)
        if not live.configured:
            abort(404)
        live.start()
        if not live.open_stream():
            return Response("Trop de spectateurs en même temps ; les chiffres restent à jour sur la page.", 503)
        return Response(live.frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/live/<key>/source")
    def live_source(key):
        """The YouTube player of a livecam alone, full window, for the operator to share as a tab."""
        live = pick(key)
        if live.youtube is None:
            abort(404)
        return render_template("live_source.html", live=live)

    @app.post("/live/<key>/frame")
    def live_frame(key):
        """One frame of the shared tab (JPEG), sent by the live page as the player plays. Analysed, never written."""
        live = pick(key)
        if live.tab is None:
            abort(404)
        if not request.content_length or request.content_length > TAB_MAX_BYTES:
            abort(413)
        live.start()
        if not live.tab.push(request.get_data(cache=False)):
            abort(400)
        return Response(status=204)

    @app.post("/live/<key>/frame/end")
    def live_frame_end(key):
        """The page stopped sharing the tab."""
        live = pick(key)
        if live.tab is None:
            abort(404)
        live.tab.end()
        return Response(status=204)

    @app.get("/live/<key>/still.jpg")
    def live_still(key):
        """A small still of the livecam, a few seconds old, for the camera list."""
        jpeg = pick(key).thumb
        if jpeg is None:
            abort(404)
        return Response(jpeg, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/live", defaults={"key": None})
    @app.get("/api/live/<key>")
    def api_live(key):
        live = pick(key)
        return jsonify(configured=live.configured, key=live.key, name=live.name, **live.snapshot(),
                       minutes=db.live_minutes(con, live.store, 30) if live.configured else [])

    @app.get("/")
    def home():
        """The station in 3D with every camera on it (ADR 0015, 0055)."""
        if not db.cameras(con) and not any(lv.configured for lv in lives):
            return render_template("empty.html")
        return render_template("station.html", now=datetime.now(LOCAL_TZ),
                               data=station(con, overview(), lives))

    @app.get("/api/station")
    def api_station():
        return jsonify(station(con, overview(), lives))

    app.extensions["flowview"] = {"con": con, "scheduler": sched, "detector": detector, "lives": lives}
    return app
