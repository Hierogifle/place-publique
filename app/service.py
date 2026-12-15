"""One measure of one camera, the alert rule, and the scheduler that repeats measures.

A camera that does not answer is retried a few times; if it still fails, a `no_data` measure is stored
(no count at all): a silent camera must never look like an empty slope.
"""
from __future__ import annotations

import io
import ipaddress
import os
import socket
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from PIL import Image

from app import db
from app.inference import annotate, count

USER_AGENT = "FlowView-school-project/0.1 (Place Publique)"
LOCAL_TZ = ZoneInfo("Europe/Paris")
RETRIES = 3
RETRY_WAIT_S = 2.0
TIMEOUT_S = 20
MAX_BYTES = 60 * 1024 * 1024   # a panorama is about 10 MB; anything far bigger is not a webcam image
# Local and private addresses are refused unless explicitly allowed (the local replay of the demo needs it).
ALLOW_LOCAL = os.environ.get("FLOWVIEW_ALLOW_LOCAL") == "1"


class UnsafeURL(ValueError):
    pass


def check_url(url: str, allow_local: bool = ALLOW_LOCAL) -> None:
    """Refuse anything but http(s) to a public address, so the server cannot be used to reach its own network."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise UnsafeURL("only http(s) URLs with a host name")
    if allow_local:
        return
    host = u.hostname.rstrip(".").lower()
    try:
        infos = socket.getaddrinfo(host, u.port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise UnsafeURL(f"unknown host {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
                or ip.is_unspecified):
            raise UnsafeURL(f"{host} resolves to a local or private address")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None    # a redirect could lead to an address that check_url never saw


_OPENER = urllib.request.build_opener(_NoRedirect)

# Alert rule (proposed by the agent, ADR 0038): above the usual level for this hour of the day.
ALERT_RATIO = 1.5          # at least 50 % above the normal
ALERT_MIN_GAP = 5          # and at least 5 people more, so that 2 instead of 1 never raises an alert
NORMAL_MIN_POINTS = 3      # a normal needs at least 3 earlier measures at the same hour


def fetch(url: str, retries: int = RETRIES, wait_s: float = RETRY_WAIT_S,
          allow_local: bool = ALLOW_LOCAL) -> tuple[Image.Image, str | None, int]:
    """Download and decode an image; returns (image, capture time if the source sends one, attempts)."""
    last = None
    for attempt in range(1, retries + 1):
        try:
            check_url(url, allow_local)      # again at every fetch: a host name can change address
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with _OPENER.open(req, timeout=TIMEOUT_S) as r:
                data = r.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError("image too large")
                captured = r.headers.get("X-Capture-Time")
            img = Image.open(io.BytesIO(data))
            img.load()
            return img.convert("RGB"), captured, attempt
        except Exception as e:  # noqa: BLE001 - network error, HTTP error, broken image: all mean "no image"
            last = e
            if attempt < retries:
                time.sleep(wait_s)
    raise RuntimeError(f"{type(last).__name__}: {last}") from last


def measure(con, detector, cam: dict, media_dir: Path, retries: int = RETRIES, wait_s: float = RETRY_WAIT_S,
            allow_local: bool = ALLOW_LOCAL) -> dict:
    fetched = db.utc_now()
    try:
        img, captured, attempts = fetch(cam["url"], retries, wait_s, allow_local)
    except RuntimeError as e:
        mid = db.add_measure(con, cam["id"], "no_data", error=str(e)[:300], attempts=retries, fetched_utc=fetched)
        return {"id": mid, "status": "no_data", "error": str(e)}
    res = count(img, detector, cam["classes"], cam["zones_key"])
    media_dir.mkdir(parents=True, exist_ok=True)
    name = f"cam{cam['id']}_{fetched.replace(':', '').replace('+', '_')}.jpg"
    annotate(img, res.boxes).save(media_dir / name, quality=85)
    mid = db.add_measure(con, cam["id"], "ok", total=res.total, counts=res.counts, zones=res.zones, image=name,
                         captured_utc=captured, attempts=attempts, fetched_utc=fetched)
    return {"id": mid, "status": "ok", "total": res.total, "counts": res.counts, "zones": res.zones, "image": name}


def local_hour(m: dict) -> int:
    t = datetime.fromisoformat(m["captured_utc"] or m["fetched_utc"])
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.astimezone(LOCAL_TZ).hour


def normal_of(earlier: list[int]) -> float | None:
    """The normal for an hour: median of the earlier measures at the same local hour (capture time when known)."""
    return float(median(earlier)) if len(earlier) >= NORMAL_MIN_POINTS else None


def is_alert(total: int | None, normal: float | None) -> bool:
    if total is None or normal is None:
        return False
    return total >= ALERT_RATIO * normal and total - normal >= ALERT_MIN_GAP


def series(con, cam_id: int, limit: int = 500) -> list[dict]:
    """Measures in time order with their normal and alert flag; no_data points keep total = None."""
    hist = db.measures(con, cam_id, limit)
    out, by_hour = [], {}
    for m in hist:
        n = None
        if m["status"] == "ok":
            earlier = by_hour.setdefault(local_hour(m), [])
            n = normal_of(earlier)
            earlier.append(m["total"])
        out.append({"id": m["id"], "t": m["fetched_utc"], "captured": m["captured_utc"], "status": m["status"],
                    "total": m["total"], "normal": n, "alert": is_alert(m["total"], n), "image": m["image"],
                    "zones": m["zones"], "counts": m["counts"]})
    return out


class Scheduler:
    """One APScheduler job per active camera, at the camera's own interval."""

    def __init__(self, con, detector, media_dir: Path, allow_local: bool = ALLOW_LOCAL):
        from apscheduler.schedulers.background import BackgroundScheduler
        self.con, self.detector, self.media_dir, self.allow_local = con, detector, media_dir, allow_local
        self.sched = BackgroundScheduler(timezone="UTC", job_defaults={"coalesce": True, "max_instances": 1})

    def _run(self, cam_id: int) -> None:
        cam = db.camera(self.con, cam_id)
        if cam and cam["active"]:
            measure(self.con, self.detector, cam, self.media_dir, allow_local=self.allow_local)

    def sync(self) -> None:
        """Add, update or remove jobs so they match the cameras table."""
        wanted = {f"cam{c['id']}": c for c in db.cameras(self.con, active_only=True)}
        for job in self.sched.get_jobs():
            if job.id not in wanted:
                job.remove()
        for jid, c in wanted.items():
            job = self.sched.get_job(jid)
            if job is None or job.trigger.interval.total_seconds() != c["interval_s"]:
                self.sched.add_job(self._run, "interval", seconds=c["interval_s"], args=[c["id"]], id=jid,
                                   replace_existing=True, next_run_time=datetime.now(UTC))

    def start(self) -> None:
        self.sync()
        self.sched.start()
