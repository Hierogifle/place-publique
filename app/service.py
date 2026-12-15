"""One measure of one camera, the alert rule, and the scheduler that repeats measures.

A camera that does not answer is retried a few times; if it still fails, a `no_data` measure is stored
(no count at all): a silent camera must never look like an empty slope.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import os
import socket
import ssl
import time
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from PIL import Image

from app import db
from app.inference import annotate, count, threshold

USER_AGENT = "FlowView-school-project/0.1 (Place Publique)"
LOCAL_TZ = ZoneInfo("Europe/Paris")
RETRIES = 3
RETRY_WAIT_S = 2.0
TIMEOUT_S = 20
KEEP_IMAGES_S = 24 * 3600     # analysed images are kept one day, then erased; counts stay (ADR 0046)
MAX_BYTES = 60 * 1024 * 1024   # a panorama is about 10 MB; anything far bigger is not a webcam image
# Local and private addresses are refused unless explicitly allowed (the local replay of the demo needs it).
ALLOW_LOCAL = os.environ.get("FLOWVIEW_ALLOW_LOCAL") == "1"


class UnsafeURL(ValueError):
    pass


def check_url(url: str, allow_local: bool = ALLOW_LOCAL) -> str:
    """Refuse anything but http(s) to a public address; return the checked IP address to connect to.

    The caller connects to this exact address (see _get), so a host name cannot switch to an internal
    address between the check and the connection (DNS rebinding)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise UnsafeURL("only http(s) URLs with a host name")
    host = u.hostname.rstrip(".").lower()
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, ValueError) as e:
        raise UnsafeURL(f"unknown host or port in {url}") from e
    ips = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not allow_local and any(not ip.is_global or ip.is_multicast for ip in ips):
        raise UnsafeURL(f"{host} resolves to a local or private address")
    return str(ips[0])


class _PinnedHTTPS(http.client.HTTPSConnection):
    """HTTPS to a given IP address, with the certificate still checked against the host name (SNI)."""

    def __init__(self, host: str, port: int, ip: str, timeout: float):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _get(url: str, allow_local: bool) -> tuple[bytes, str | None]:
    """One GET to the checked IP address; no proxy, no redirect followed (anything but 200 is a failure)."""
    ip = check_url(url, allow_local)
    u = urllib.parse.urlparse(url)
    https = u.scheme == "https"
    port = u.port or (443 if https else 80)
    host = u.hostname
    conn = _PinnedHTTPS(host, port, ip, TIMEOUT_S) if https else http.client.HTTPConnection(ip, port, timeout=TIMEOUT_S)
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    default = port == (443 if https else 80)
    try:
        conn.request("GET", path, headers={"Host": host if default else f"{host}:{port}", "User-Agent": USER_AGENT})
        r = conn.getresponse()
        if r.status != 200:
            raise OSError(f"HTTP {r.status}")
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("image too large")
        return data, r.getheader("X-Capture-Time")
    finally:
        conn.close()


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
            data, captured = _get(url, allow_local)     # checked again at every fetch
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
    when = datetime.fromisoformat(captured or fetched)
    when = (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(LOCAL_TZ)
    res = count(img, detector, cam["classes"], cam["zones_key"], threshold(cam["zones_key"], when))
    media_dir.mkdir(parents=True, exist_ok=True)
    name = f"cam{cam['id']}_{fetched.replace(':', '').replace('+', '_')}.jpg"
    annotate(img, res.boxes).save(media_dir / name, quality=85)
    mid = db.add_measure(con, cam["id"], "ok", total=res.total, counts=res.counts, zones=res.zones, image=name,
                         captured_utc=captured, attempts=attempts, fetched_utc=fetched)
    purge_images(con, media_dir)
    return {"id": mid, "status": "ok", "total": res.total, "counts": res.counts, "zones": res.zones, "image": name}


def purge_images(con, media_dir: Path, keep_s: int = KEEP_IMAGES_S, now: datetime | None = None) -> int:
    """Erase the analysed images older than keep_s (ADR 0046): the files, and their name in the measures.
    Stray files of the media folder (images sent to /api/infer) follow the same rule, by file date.
    Returns the number of files erased."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(seconds=keep_s)
    erased = 0
    for m in db.images_before(con, cutoff.isoformat(timespec="seconds")):
        f = media_dir / m["image"]
        if f.exists():
            f.unlink()
            erased += 1
        db.forget_image(con, m["id"])
    if media_dir.exists():
        for f in media_dir.glob("infer_*.jpg"):
            if f.stat().st_mtime < cutoff.timestamp():
                f.unlink()
                erased += 1
    return erased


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
