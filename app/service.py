"""One measure of one camera, the alert rule, and the scheduler that repeats measures.

A camera that does not answer is retried a few times; if it still fails, a `no_data` measure is stored
(no count at all): a silent camera must never look like an empty slope.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.parse
from bisect import bisect_left, bisect_right
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

from PIL import Image

from app import db
from app.inference import annotate, box_list, count, counted, threshold
from flowview.integrity import is_doubled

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


# Alert rule (Romuald, ADR 0058): more than 2 standard deviations away from the expected level for this time of day,
# above ("trop de monde") or below ("il n'y a personne"). ADR 0038 used 1.5 x the median before.
ALERT_SD = 2               # how many standard deviations away
ALERT_MIN_GAP = 5          # and at least 5 people away, so that 2 instead of 0 never raises an alert
NORMAL_MIN_POINTS = 3      # a normal needs at least 3 earlier measures at the same hour (normal_of)
NORMAL_MIN_DAYS = 3        # the usual level needs at least 3 earlier days of the same kind (usual)
NORMAL_WINDOW_MIN = 30     # measures within 30 min of the same time of day count, weighted by closeness
HISTORY_ROWS = 40_000      # history read to compute the usual level: about 4 months at one measure every 5 min


# Full-resolution source (ADR 0051): the official webcam-hd viewer asks this address for the time of its
# current image, then loads that image in full resolution from its archive bucket. The service does the
# same two requests, nothing else. The public "live" image of the same camera is only 600 px high.
VIEWER_LAST_UPDATE = re.compile(r"^https://app\.webcam-hd\.com/api/webcam/([\w.-]+)/([\w.-]+)/last-update(\?[\w=&]*)?$")
VIEWER_IMAGE = "https://skol-webcams-archives.s3.fr-par.scw.cloud/archives/{folder}/mega/{t:%Y/%m/%d}/{prefix}-{t:%Y%m%dT%H%M%SZ}.jpg"


def resolve(url: str, allow_local: bool = ALLOW_LOCAL) -> tuple[str, str | None]:
    """The image address to fetch for a camera URL, and its capture time when the source gives it.

    A plain image URL is returned as is. A viewer "last-update" URL is read, and the full-resolution
    image it points to is returned, with its capture time (UTC, ISO)."""
    m = VIEWER_LAST_UPDATE.match(url)
    if not m:
        return url, None
    data, _ = _get(url, allow_local)
    t = datetime.fromisoformat(json.loads(data)["lastUpdate"]).astimezone(UTC)
    return VIEWER_IMAGE.format(folder=m.group(2), prefix=m.group(1), t=t), t.isoformat(timespec="seconds")


def fetch(url: str, retries: int = RETRIES, wait_s: float = RETRY_WAIT_S,
          allow_local: bool = ALLOW_LOCAL) -> tuple[Image.Image, str | None, int, str]:
    """Download and decode an image; returns (image, capture time if the source sends one, attempts, SHA-256 of
    the file)."""
    last = None
    for attempt in range(1, retries + 1):
        try:
            data, captured = _get(url, allow_local)     # checked again at every fetch
            img = Image.open(io.BytesIO(data))
            img.load()
            return img.convert("RGB"), captured, attempt, hashlib.sha256(data).hexdigest()
        except Exception as e:  # noqa: BLE001 - network error, HTTP error, broken image: all mean "no image"
            last = e
            if attempt < retries:
                time.sleep(wait_s)
    raise RuntimeError(f"{type(last).__name__}: {last}") from last


REJECTED = "Image mal assemblée"     # start of the error of a received but rejected image (ADR 0052)
# Cameras whose image is shown but never run through the detector: Vanoise Express films the valley from far away, no
# one can be seen on it (Romuald, 18/12/2026). Stored as no_data with this text: no count, never a false zero.
NOT_COUNTED = {"Vanoise Express"}
NOT_COUNTED_TEXT = "Caméra non comptée : elle filme la vallée de loin, personne n'y est visible"


def measure(con, detector, cam: dict, media_dir: Path, retries: int = RETRIES, wait_s: float = RETRY_WAIT_S,
            allow_local: bool = ALLOW_LOCAL) -> dict:
    fetched = db.utc_now()
    try:
        try:
            url, stamp = resolve(cam["url"], allow_local)
        except Exception as e:  # the viewer did not answer: same as a silent camera
            raise RuntimeError(f"{type(e).__name__}: {e}") from e
        last = db.last_measure(con, cam["id"])
        if stamp and last and last["status"] == "ok" and last["captured_utc"] == stamp:
            return {"id": last["id"], "status": "same_image", "captured": stamp}   # nothing new to count
        img, captured, attempts, sha = fetch(url, retries, wait_s, allow_local)
        captured = stamp or captured
        if last and last["image_sha"] == sha:      # the webcam has not published a new photo yet (ADR 0053)
            return {"id": last["id"], "status": "same_image", "captured": last["captured_utc"]}
    except RuntimeError as e:
        mid = db.add_measure(con, cam["id"], "no_data", error=str(e)[:300], attempts=retries, fetched_utc=fetched)
        return {"id": mid, "status": "no_data", "error": str(e)}
    media_dir.mkdir(parents=True, exist_ok=True)
    name = f"cam{cam['id']}_{fetched.replace(':', '').replace('+', '_')}.jpg"
    if cam["name"] in NOT_COUNTED:      # shown as it is, no detection run on it
        img.convert("RGB").save(media_dir / name, quality=85)
        mid = db.add_measure(con, cam["id"], "no_data", error=NOT_COUNTED_TEXT, image=name, captured_utc=captured,
                             attempts=attempts, fetched_utc=fetched, image_sha=sha)
        purge_images(con, media_dir)
        return {"id": mid, "status": "no_data", "error": NOT_COUNTED_TEXT, "image": name}
    doubled, score, shift = is_doubled(img)
    if doubled:   # a badly stitched view: its count would mean nothing (ADR 0052); the image stays 24 h, as proof
        img.convert("RGB").save(media_dir / name, quality=85)
        error = f"{REJECTED} : la scène y apparaît deux fois, la copie {shift * 100:.0f} % plus bas (score {score:.2f})".replace(".", ",")
        mid = db.add_measure(con, cam["id"], "no_data", error=error, image=name, captured_utc=captured,
                             attempts=attempts, fetched_utc=fetched, image_sha=sha)
        purge_images(con, media_dir)
        return {"id": mid, "status": "no_data", "error": error, "image": name}
    when = datetime.fromisoformat(captured or fetched)
    when = (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(LOCAL_TZ)
    classes = list(dict.fromkeys([*cam["classes"], *counted()]))     # a new model's classes count everywhere
    res = count(img, detector, classes, cam["zones_key"], threshold(cam["zones_key"], when))
    annotate(img, res.boxes, frames=False).save(media_dir / name, quality=85)   # the page draws the boxes over it
    mid = db.add_measure(con, cam["id"], "ok", total=res.total, counts=res.counts, zones=res.zones, image=name,
                         captured_utc=captured, attempts=attempts, fetched_utc=fetched, image_sha=sha,
                         boxes=box_list(res, img.size))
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


def local_time(m: dict) -> datetime:
    """Local time of a measure: when the picture was taken if the source says so, else when it was fetched."""
    t = datetime.fromisoformat(m["captured_utc"] or m["fetched_utc"])
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    return t.astimezone(LOCAL_TZ)


def local_hour(m: dict) -> int:
    return local_time(m).hour


def easter(year: int) -> date:
    """Easter Sunday, Gregorian calendar (anonymous algorithm, Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    lw = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * lw) // 433
    month = (h + lw - 7 * m + 90) // 25
    return date(year, month, (h + lw - 7 * m + 33 * month + 19) % 32)


def public_holidays(year: int) -> dict[date, str]:
    """The 11 public holidays of metropolitan France (Code du travail, art. L3133-1)."""
    e = easter(year)
    return {date(year, 1, 1): "Jour de l'an", e + timedelta(days=1): "Lundi de Pâques", date(year, 5, 1): "Fête du travail",
            date(year, 5, 8): "Victoire 1945", e + timedelta(days=39): "Ascension", e + timedelta(days=50): "Lundi de Pentecôte",
            date(year, 7, 14): "Fête nationale", date(year, 8, 15): "Assomption", date(year, 11, 1): "Toussaint",
            date(year, 11, 11): "Armistice", date(year, 12, 25): "Noël"}


SCHOOL_HOLIDAYS_FILE = Path("configs/vacances_scolaires.json")
_school: list[tuple[date, date, str, list[str]]] | None = None
_labels: dict[str, str] = {}


def _load_school() -> list[tuple[date, date, str, list[str]]]:
    global _school, _labels
    if _school is None:
        cfg = json.loads(SCHOOL_HOLIDAYS_FILE.read_text(encoding="utf-8")) if SCHOOL_HOLIDAYS_FILE.exists() else {}
        _labels = cfg.get("labels", {})
        _school = [(date.fromisoformat(p["first"]), date.fromisoformat(p["last"]), p["name"], p["zones"])
                   for p in cfg.get("periods", [])]
    return _school


def school_holidays(d: date) -> list[str]:
    """Groups on school holiday that day (French zones A, B, C; BE-FR, BE-NL, NL-N/M/Z, UK), from
    configs/vacances_scolaires.json."""
    return sorted({z for first, last, _, zones in _load_school() if first <= d <= last for z in zones})


def who_is_off(groups: list[str]) -> str:
    """'zones A et C, Flandre et Pays-Bas': the groups on holiday, in words, French zones first."""
    _load_school()
    fr = [g for g in groups if g in ("A", "B", "C")]
    parts = [("zone " if len(fr) == 1 else "zones ") + and_join(fr)] if fr else []
    for g in groups:
        label = _labels.get(g, g)
        if g not in fr and label not in parts:
            parts.append(label)
    return and_join(parts)


def and_join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " et " + items[-1] if items else ""


def day_kind(d: date) -> str:
    """The kind of day a measure is compared with: a ski area fills up when people are off.

    'vacances': at least one group is on school holiday (French zone, Belgium, the Netherlands or England; weekends
    included): the ski area fills up with foreign skiers too; 'repos': Saturday, Sunday or public
    holiday outside school holidays; 'semaine': the rest."""
    if school_holidays(d):
        return "vacances"
    return "repos" if d.weekday() >= 5 or d in public_holidays(d.year) else "semaine"


def normal_of(earlier: list[int]) -> float | None:
    """The normal for an hour: median of the earlier measures at the same local hour (capture time when known)."""
    return float(median(earlier)) if len(earlier) >= NORMAL_MIN_POINTS else None


def weighted_quantiles(values: list[float], weights: list[float], qs: tuple[float, ...]) -> list[float]:
    """Quantiles of a weighted sample, interpolated between the weighted mid-points (Hyndman and Fan, type 5)."""
    pairs = sorted(zip(values, weights, strict=True))
    total = sum(w for _, w in pairs)
    cum, mids = 0.0, []
    for _, w in pairs:
        mids.append((cum + w / 2) / total)
        cum += w
    out = []
    for q in qs:
        if q <= mids[0]:
            out.append(float(pairs[0][0]))
        elif q >= mids[-1]:
            out.append(float(pairs[-1][0]))
        else:
            i = bisect_left(mids, q)
            (v0, _), (v1, _) = pairs[i - 1], pairs[i]
            out.append(v0 + (v1 - v0) * (q - mids[i - 1]) / (mids[i] - mids[i - 1]))
    return out


def usual(days: dict[date, tuple[list[int], list[int]]], minute: int, window: int = NORMAL_WINDOW_MIN,
          min_days: int = NORMAL_MIN_DAYS) -> dict | None:
    """The expected level at a time of day, from earlier days: {normal, sd, low, high, days} or None.

    days maps a date to its measures (minutes since local midnight, sorted, and the matching totals). Measures within
    `window` minutes count with a tricube weight (1 - (gap/window)^3)^3: a local smoothing, so the expected level does
    not jump from one hour to the next. Each day weighs the same whatever its number of measures. normal is the
    weighted mean, sd the standard deviation between days (never under the counting noise sqrt(mean), nor under 1);
    low and high are mean -/+ ALERT_SD standard deviations, the band outside which an alert is raised (ADR 0058)."""
    per_day = []
    for mins, totals in days.values():
        picks = [(totals[i], abs(mins[i] - minute))
                 for i in range(bisect_left(mins, minute - window), bisect_right(mins, minute + window))]
        if not picks:
            continue
        w = [(1 - (gap / (window + 1)) ** 3) ** 3 for _, gap in picks]
        per_day.append(sum(v * wi for (v, _), wi in zip(picks, w, strict=True)) / sum(w))   # the day's level then
    n = len(per_day)
    if n < min_days:
        return None
    mean = sum(per_day) / n
    sd = (sum((v - mean) ** 2 for v in per_day) / (n - 1)) ** 0.5
    sd = max(sd, mean ** 0.5, 1.0)
    return {"normal": mean, "sd": sd, "low": max(0.0, mean - ALERT_SD * sd), "high": mean + ALERT_SD * sd, "days": n}


def is_alert(total: int | None, normal: float | None, sd: float | None) -> bool:
    """Too many people: more than ALERT_SD standard deviations above the expected level, and at least ALERT_MIN_GAP
    people more."""
    if total is None or normal is None or sd is None:
        return False
    return total > normal + ALERT_SD * sd and total - normal >= ALERT_MIN_GAP


def is_below(total: int | None, normal: float | None, sd: float | None) -> bool:
    """Too few people (a lift that empties while it usually queues): the same rule, below."""
    if total is None or normal is None or sd is None:
        return False
    return total < normal - ALERT_SD * sd and normal - total >= ALERT_MIN_GAP


def forecast(con, cam_id: int, day: date, start_min: int = 8 * 60, end_min: int = 20 * 60, step: int = 15,
             history: int = HISTORY_ROWS) -> list[dict]:
    """What a day should look like, slot by slot: the usual level of earlier days of the same kind (every kind while
    fewer than 3 are known), as in series. [{m, normal, low, high, days, basis}], None where nothing is known."""
    same: dict[date, tuple[list[int], list[int]]] = {}
    every: dict[date, tuple[list[int], list[int]]] = {}
    kind = day_kind(day)
    for m in db.measures(con, cam_id, history):
        t = local_time(m)
        if m["status"] != "ok" or t.date() >= day:
            continue
        minute = t.hour * 60 + t.minute
        for store in ((same,) if day_kind(t.date()) == kind else ()) + (every,):
            mins, totals = store.setdefault(t.date(), ([], []))
            i = bisect_right(mins, minute)
            mins.insert(i, minute)
            totals.insert(i, m["total"])
    out = []
    for minute in range(start_min, end_min + 1, step):
        u, basis = usual(same, minute), kind
        if u is None:
            u, basis = usual(every, minute), "tous"
        out.append({"m": minute, "normal": u and u["normal"], "sd": u and u["sd"], "low": u and u["low"], "high": u and u["high"],
                    "days": u["days"] if u else 0, "basis": basis if u else None})
    return out


def series(con, cam_id: int, limit: int = 500, history: int = HISTORY_ROWS) -> list[dict]:
    """The last `limit` measures in time order, each with the usual level and the alert flag; no_data points keep
    total = None.

    The usual level of a measure comes from the earlier days of the same kind (working day, weekend and public
    holiday, or school holidays), around the same time of day (usual): 'normal' is its median, 'low' and 'high' the
    band 8 days out of 10 stay in. While fewer than 3 days of that kind are known, every kind of day is used
    ('basis' = 'tous'). Up to `history` earlier measures are read for that."""
    hist = db.measures(con, cam_id, max(limit, history))
    out = []
    by_kind: dict[str, dict[date, tuple[list[int], list[int]]]] = {}
    every: dict[date, tuple[list[int], list[int]]] = {}
    start = len(hist) - limit
    for idx, m in enumerate(hist):
        t = local_time(m)
        d, minute = t.date(), t.hour * 60 + t.minute
        kind = day_kind(d)
        u = basis = None
        if m["status"] == "ok":
            if idx >= start:
                same = {k: v for k, v in by_kind.get(kind, {}).items() if k != d}
                u, basis = usual(same, minute), kind
                if u is None:
                    u, basis = usual({k: v for k, v in every.items() if k != d}, minute), "tous"
                basis = basis if u is not None else None
            for store in (by_kind.setdefault(kind, {}), every):
                mins, totals = store.setdefault(d, ([], []))
                i = bisect_right(mins, minute)
                mins.insert(i, minute)
                totals.insert(i, m["total"])
        if idx < start:
            continue
        n = u["normal"] if u else None
        out.append({"id": m["id"], "t": m["fetched_utc"], "captured": m["captured_utc"], "status": m["status"],
                    "total": m["total"], "normal": n, "sd": u["sd"] if u else None,
                    "low": u["low"] if u else None, "high": u["high"] if u else None,
                    "days": u["days"] if u else 0, "basis": basis, "kind": kind,
                    "holiday": public_holidays(t.year).get(d), "school_zones": (off := school_holidays(d)),
                    "off": who_is_off(off),
                    "alert": is_alert(m["total"], n, u and u["sd"]), "below": is_below(m["total"], n, u and u["sd"]),
                    "image": m["image"],
                    "zones": m["zones"], "counts": m["counts"], "error": m["error"], "boxes": m.get("boxes")})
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
