"""Live mode (ADR 0049, 0054): follow people on a video and count passages across a line, as the video plays.

Sources are set by whoever runs the service, never by a web form:
- FLOWVIEW_LIVECAMS: the station's livecams to follow, by key ("vagere,arc-2000" by default when the service runs).
  They are broadcast on YouTube; yt-dlp turns the video id into the stream address OpenCV reads (ADR 0054).
- FLOWVIEW_VIDEO: one more source, a video file (replayed in a loop at its own speed) or a stream address OpenCV can
  read (RTSP, HLS). FLOWVIEW_LINE places its counting line, as fractions of width and height ("x0,y0,x1,y1").

A stream is read by its own thread that keeps its last 4 seconds; the detector walks through them at its own pace
and jumps ahead when it falls behind, so the picture shown stays within seconds of the present. A cut stream is opened again, after 5 s then longer waits (a YouTube address lasts a few hours).
Track numbers live in memory only and are not drawn; only counts per minute reach the database (table
live_minutes). Frames are shown and never written (conformite.md).
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime
from pathlib import Path

from app import db

# flowview.track (numpy, scipy, OpenCV) and yt_dlp are imported only when a source is set: the service runs without.

# The station's livecams (lesarcs.com/fr/livecams, checked live on 16/12/2026). They tour their views ('tour'):
# passages are counted only while the camera stands still (flowview.track.CameraMotion), across a line in the middle
# of whatever view it shows; people in view are counted all the time. Positions: docs/sources.md § 1.2.
# 'view_match': the lowest likeness of two stops on the same view (flowview.track.ViewBook), halfway between the
# same-view and other-view likeness measured on 40 min of each livecam, night of 16/12 (ADR 0056).
LIVECAMS = {
    "vagere": {"name": "Vagère", "place": "Arc 1800, départ du télésiège de la Vagère",
               "page": "https://www.lesarcs.com/fr/livecams/livecam-vagere", "source": "youtube:SXXHa5SoAHo",
               "line": "0.5,0.55,0.5,1", "tour": True, "view_match": 0.58,
               "lnglat": [6.779448, 45.573521], "sector": "1800", "lift": "Vagère"},
    "arc-2000": {"name": "Arc 2000", "place": "Front de neige d'Arc 2000, au pied des résidences",
                 "page": "https://www.lesarcs.com/fr/livecams/livecam-arc-2000", "source": "youtube:B0vZX9GnpxI",
                 "line": "0.5,0.45,0.5,1", "tour": True, "view_match": 0.25,
                 "lnglat": [6.831508, 45.570226], "sector": "2000", "lift": None},
    "varet": {"name": "Varet", "place": "Sommet du Varet, Arc 2000",
              "page": "https://www.lesarcs.com/fr/livecams/livecam-varet", "source": "youtube:BuB981VNriE",
              "line": "0.5,0.5,0.5,1", "tour": True,
              "lnglat": [6.836826, 45.554962], "sector": "2000", "lift": "Varet"},
}
DEFAULT_LIVECAMS = "vagere,arc-2000"
MAX_VIEWERS = 3        # each open stream holds one of the server's threads; the measures need the rest
DISPLAY_WIDTH = 1280   # the picture sent to the browser; the detector sees the full frame
STALL_S = 15           # no new picture for this long: the stream is opened again


def parse_line(text: str | None) -> tuple[float, float, float, float]:
    vals = tuple(float(v) for v in (text or "0.05,0.6,0.95,0.6").split(","))
    if len(vals) != 4 or not all(0 <= v <= 1 for v in vals):
        raise ValueError("FLOWVIEW_LINE: four fractions between 0 and 1, x0,y0,x1,y1")
    return vals


def resolve(source: str) -> str:
    """The address OpenCV reads. 'youtube:<id>' becomes the live's HLS address, valid a few hours (ADR 0054)."""
    if not source.startswith("youtube:"):
        return source
    vid = source.removeprefix("youtube:")
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
        raise ValueError("youtube:<id of 11 characters>")
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "format": "best[height<=1080]", "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)["url"]


def from_env(scheduled: bool) -> list[dict]:
    """The sources to follow: the livecams named in FLOWVIEW_LIVECAMS, then FLOWVIEW_VIDEO."""
    keys = os.environ.get("FLOWVIEW_LIVECAMS", DEFAULT_LIVECAMS if scheduled else "")
    out = []
    for k in (k.strip() for k in keys.split(",")):
        if k and k not in LIVECAMS:
            raise ValueError(f"FLOWVIEW_LIVECAMS: unknown livecam {k!r}, choose among {', '.join(LIVECAMS)}")
        if k:
            out.append({"key": k, **LIVECAMS[k]})
    if os.environ.get("FLOWVIEW_VIDEO"):
        out.append({"key": "video", "name": "Vidéo", "place": "", "page": None,
                    "source": os.environ["FLOWVIEW_VIDEO"], "line": os.environ.get("FLOWVIEW_LINE")})
    return out


class Recent:
    """Reads a stream in its own thread and keeps its last few seconds, numbered.

    A YouTube live comes in chunks of a few seconds: keeping only the newest frame would leave one frame per chunk.
    The analyser walks through what is kept at its own pace and jumps ahead when it falls more than that behind."""

    def __init__(self, cap, keep: int = 120):
        self.cap, self.buf, self.no, self.alive = cap, deque(maxlen=keep), 0, True
        self.cond = threading.Condition()
        self.halt = threading.Event()
        self.thread = threading.Thread(target=self._read, name="flowview-live-read", daemon=True)
        self.thread.start()

    def _read(self) -> None:
        while not self.halt.is_set():
            ok, frame = self.cap.read()
            with self.cond:
                if not ok:
                    self.alive = False
                    self.cond.notify_all()
                    return
                self.no += 1
                self.buf.append((self.no, frame))
                self.cond.notify_all()

    def after(self, no: int, step: int = 1, timeout: float = STALL_S):
        """The frame `step` numbers after `no` (or the oldest kept, if that one is gone), with its number;
        (None, no) if the stream ended or stalled."""
        with self.cond:
            self.cond.wait_for(lambda: self.no >= no + step or not self.alive, timeout)
            if self.no <= no:
                return None, no
            target = min(max(no + step, self.buf[0][0]), self.no)
            return next((f, n) for n, f in self.buf if n >= target)

    def close(self) -> None:
        self.halt.set()
        self.thread.join(timeout=STALL_S)


class Live:
    def __init__(self, con, detector, source: str | None = None, line: str | None = None, loop: bool | None = None,
                 key: str = "video", name: str = "Vidéo", place: str = "", page: str | None = None,
                 tour: bool = False, views_path: Path | None = None, view_match: float = 0.6):
        self.con, self.detector, self.tour = con, detector, tour
        self.key, self.name, self.place, self.page = key, name, place, page
        self.source = source if source is not None else os.environ.get("FLOWVIEW_VIDEO")
        self.line = parse_line(line if line is not None else os.environ.get("FLOWVIEW_LINE"))
        # the database row says which livecam, never a stream address (it may hold a user name and password)
        self.store = key if key in LIVECAMS else self.source
        self.directions = ("", "")                                     # ('vers la gauche', 'vers la droite')...
        if self.source:
            from flowview.track import LineCounter
            x0, y0, x1, y1 = self.line
            self.directions = LineCounter((x0, y0), (x1, y1)).directions()
        self.is_file = bool(self.source and "://" not in self.source and not self.source.startswith("youtube:"))
        self.loop = self.is_file if loop is None else loop
        self.lock = threading.Lock()
        self.jpeg: bytes | None = None
        self.state = {"running": False, "people": 0, "forward": 0, "backward": 0, "analysed_per_s": None,
                      "error": None, "started_utc": None, "moving": False}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.viewers = 0
        self._minute: str | None = None
        self._acc: dict | None = None
        self.retry_s = 5.0                                             # first wait before opening a cut stream again
        # a touring camera: the views it stops on, learnt as it goes or from a long recording, kept across restarts
        self.views_path, self.book = views_path, None
        if tour:
            from flowview.track import ViewBook
            self.book = ViewBook(min_corr=view_match)
            if views_path is not None and Path(views_path).exists():
                self.book.load(views_path)
        self.state.update(view=None, views=[], present=None, groups=[])

    @classmethod
    def of(cls, con, detector, cam: dict, views_dir: Path | None = None) -> Live:
        return cls(con, detector, source=cam["source"], line=cam.get("line"), key=cam["key"], name=cam["name"],
                   place=cam.get("place", ""), page=cam.get("page"), tour=cam.get("tour", False),
                   views_path=None if views_dir is None else Path(views_dir) / f"{cam['key']}.npz",
                   view_match=cam.get("view_match", 0.6))

    @property
    def configured(self) -> bool:
        return bool(self.source)

    def start(self) -> None:
        if not self.configured or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"flowview-live-{self.key}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def snapshot(self) -> dict:
        with self.lock:
            return dict(self.state)

    def _run(self) -> None:
        import cv2
        wait, counter = self.retry_s, None
        try:
            while not self._stop.is_set():
                try:
                    cap = cv2.VideoCapture(resolve(self.source))
                except Exception as e:  # noqa: BLE001 - YouTube refused or the network is down: try again later
                    print(f"live {self.key}: source not resolved ({type(e).__name__})", flush=True)
                    cap = None
                if cap is None or not cap.isOpened():
                    with self.lock:
                        self.state["error"] = "La source vidéo ne s'ouvre pas." + ("" if self.is_file else
                                                                                   " Nouvel essai dans un instant.")
                    if self.is_file or self._stop.wait(wait):
                        return
                    wait = min(wait * 2, 300)
                    continue
                try:
                    counter = self._analyse(cap, counter)
                    wait = self.retry_s
                except Exception as e:  # noqa: BLE001 - the live page shows the error instead of a frozen picture
                    with self.lock:
                        self.state["error"] = "Arrêt du direct : la vidéo n'a pas pu être lue ou analysée."
                    print(f"live {self.key} stopped: {type(e).__name__}", flush=True)   # no message: it may quote the address
                    return
                finally:
                    cap.release()
                if self.is_file and not self.loop:
                    return
                if not self.is_file and not self._stop.is_set():
                    with self.lock:
                        self.state["error"] = "Flux coupé : reconnexion…"
                    self._stop.wait(wait)
        finally:
            self._save()
            with self.lock:
                self.state["running"] = False

    def _frames(self, cap, fps: float):
        """(frame, number) to analyse. A file plays at its own speed, skipping what the detector could not keep up
        with; a stream walks through its last seconds at the analysis pace."""
        if self.is_file:
            t_start, video_t, no = time.perf_counter(), 0.0, 0
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    return
                video_t, no = video_t + 1 / fps, no + 1
                ahead = video_t - (time.perf_counter() - t_start)
                if ahead > 0:
                    time.sleep(ahead)
                yield frame, no
                for _ in range(int(((time.perf_counter() - t_start) - video_t) * fps)):
                    if not cap.grab():
                        return
                    video_t, no = video_t + 1 / fps, no + 1
            return
        recent = Recent(cap, keep=int(4 * fps))
        try:
            no, t_last = 0, time.perf_counter()
            while not self._stop.is_set():
                step = max(1, round((time.perf_counter() - t_last) * fps))   # the video time the analysis took
                t_last = time.perf_counter()
                frame, no = recent.after(no, step)
                if frame is None:
                    return
                yield frame, no
        finally:
            recent.close()

    def _analyse(self, cap, counter):
        """One pass on an open source, until it ends. Returns the line counter, whose totals carry over."""
        import cv2
        from PIL import Image

        from flowview.track import CameraMotion, LineCounter, Tracker, draw
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        x0, y0, x1, y1 = self.line
        if counter is None:
            counter = LineCounter((x0 * w, y0 * h), (x1 * w, y1 * h))
        else:                                               # a new pass or a reconnection: nobody carries over
            counter.a, counter.b = (x0 * w, y0 * h), (x1 * w, y1 * h)
            counter.forget(set())
        keep = max(int(fps), 8)                             # a track survives one second unseen
        tracker = Tracker(max_lost=keep)
        motion = CameraMotion() if self.tour else None
        moving = was_moving = False
        view, seen, since = None, [], None                  # the view of the current stop and the people seen on it
        with self.lock:
            self.state.update(running=True, error=None,
                              started_utc=self.state["started_utc"] or datetime.now(UTC).isoformat(timespec="seconds"))
        t_run, last_no = time.perf_counter(), 0
        for done, (frame, no) in enumerate(self._frames(cap, fps), 1):
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            dets = [(c, tuple(b)) for label, c, b in self.detector.detect(img) if label == "personne"]
            if motion is not None:
                moving = motion.update(frame)
                if motion.cut:
                    tracker.clear()             # another view: nobody carries over
                else:
                    tracker.pan(motion.dx, motion.dy)   # the camera turns: the tracks turn with the scene
                if moving and not was_moving:
                    counter.forget(set())       # the sides seen before the move mean nothing after it
                was_moving = moving
            tracks = tracker.step(dets, gap=no - last_no)
            last_no = no
            if not moving:
                counter.update(tracks)
            counter.forget({t.id for t in tracker.tracks})
            if self.book is not None:
                now = time.time()
                if not moving:
                    if view is None:                        # a new stop: which view is it?
                        view, seen, since = self.book.match(frame), [], datetime.now(UTC)
                    seen.append(len(tracks))
                    self.book.seen(view, seen, now)         # replaces this view's count, never adds to it
                elif view is not None:                      # the stop ended
                    self._end_stop(view, seen, since)
                    view = None
            shown = draw(frame, tracks, counter, len(tracks), label=False, paused=moving)
            if shown.shape[1] > DISPLAY_WIDTH:
                shown = cv2.resize(shown, (DISPLAY_WIDTH, round(shown.shape[0] * DISPLAY_WIDTH / shown.shape[1])),
                                   interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", shown, [cv2.IMWRITE_JPEG_QUALITY, 80])
            key = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
            if key != self._minute:
                self._save()
                self._minute, self._acc = key, {"f0": counter.forward, "b0": counter.backward, "max": 0, "sum": 0,
                                                "n": 0, "still": 0}
            acc = self._acc
            acc.update(max=max(acc["max"], len(tracks)), sum=acc["sum"] + len(tracks), n=acc["n"] + 1,
                       f=counter.forward, b=counter.backward, still=acc["still"] + (not moving))
            with self.lock:
                self.jpeg = buf.tobytes() if ok else self.jpeg
                self.state.update(people=len(tracks), forward=counter.forward, backward=counter.backward, moving=moving,
                                  analysed_per_s=round(done / (time.perf_counter() - t_run), 2))
                if self.book is not None:
                    now = time.time()
                    self.state.update(view=None if view is None else {"id": view["id"], "name": view["name"],
                                                                      "group": view["group"]},
                                      views=self.book.summary(now), present=self.book.present(now),
                                      groups=self.book.groups(now))
        if view is not None:
            self._end_stop(view, seen, since)
        return counter

    def _end_stop(self, view: dict, seen: list[int], since: datetime) -> None:
        if seen and self.con is not None:
            db.add_live_stop(self.con, self.store, view["id"], since.isoformat(timespec="seconds"),
                             datetime.now(UTC).isoformat(timespec="seconds"), view["count"])
        if self.views_path is not None:
            Path(self.views_path).parent.mkdir(parents=True, exist_ok=True)
            self.book.save(self.views_path)

    def _save(self) -> None:
        acc = self._acc
        if self._minute and acc and acc["n"]:
            db.add_live_minute(self.con, self.store, self._minute + ":00+00:00", acc["f"] - acc["f0"],
                               acc["b"] - acc["b0"], acc["max"], acc["sum"] / acc["n"],
                               acc["still"] / acc["n"] if self.tour else None,
                               self.book.present(time.time()) if self.book is not None else None)

    def open_stream(self) -> bool:
        with self.lock:
            if self.viewers >= MAX_VIEWERS:
                return False
            self.viewers += 1
            return True

    def frames(self):
        """MJPEG: the latest analysed frame, a few times a second. Call open_stream() first; leaving frees the seat."""
        last, sent = None, 0.0
        try:
            while not self._stop.is_set():
                with self.lock:
                    jpeg, running = self.jpeg, self.state["running"]
                if not running and self._thread is not None and not self._thread.is_alive():
                    break                                   # the video ended: free the seat
                # a new frame, or the same one every 2 s, so that a viewer who left is noticed
                if jpeg is not None and (jpeg is not last or time.monotonic() - sent > 2):
                    last, sent = jpeg, time.monotonic()
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                time.sleep(0.1)
        finally:
            with self.lock:
                self.viewers -= 1
