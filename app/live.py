"""Live mode (ADR 0049, 0054): follow people on a video and count passages across a line, as the video plays.

Sources are set by whoever runs the service, never by a web form:
- FLOWVIEW_LIVECAMS: the station's livecams to follow, by key ("vagere,arc-2000" by default when the service runs).
  They are broadcast on YouTube. Since 18/12/2026 YouTube refuses to give their stream address to the service ("Sign
  in to confirm you're not a bot"), so by default (FLOWVIEW_LIVECAM_INPUT=onglet) the service never asks YouTube: the
  operator's browser plays the live, as any viewer does, and the live page sends the frames of the tab the operator
  shares (TabFeed). FLOWVIEW_LIVECAM_INPUT=serveur goes back to yt-dlp turning the video id into the stream address
  OpenCV reads (ADR 0054).
- FLOWVIEW_VIDEO: one more source, a video file (replayed in a loop at its own speed) or a stream address OpenCV can
  read (RTSP, HLS). FLOWVIEW_LINE places its counting line, as fractions of width and height ("x0,y0,x1,y1").

A stream is read by its own thread at the video's own clock (its time stamps): a YouTube live arrives in chunks of
several seconds, read as fast as they come they would play in jerks. Read at its own pace, the video plays smoothly.
The detector takes the newest frame each time it is free: every frame it can while someone watches the livecam
(about 25 a second on the RTX 5060), a few a second otherwise, so that the watched one gets the graphics card
(ADR 0057). While someone watches, a third thread shows every frame of the video a little after it is read, and sends
it to the page: the video is continuous, the tracking follows it. The detector does not analyse every frame (about 9 of
30 a second while the graphics card also trains a model, 20 otherwise): a frame between two analyses gets each box
placed between where that person was on the analysis before and on the analysis after it. The delay is what it takes
for that next analysis to be ready, measured as the service runs (95 % of the frames of the last 10 s covered in time):
the video waits for its boxes, so that each box falls on the frame it describes.
A cut stream is opened again, after 5 s then longer waits (a YouTube address lasts a few hours).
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
              "lnglat": [6.836826, 45.554962], "sector": "2000", "lift": "Varet",
              "label_lift": 30},                     # 2 m from the Varet webcam: its label sits above
}
DEFAULT_LIVECAMS = "vagere,arc-2000,varet"
MAX_VIEWERS = 3        # each open stream holds one of the server's threads; the measures need the rest
DISPLAY_WIDTH = 1280   # the picture sent to the browser; the detector sees the full frame
STALL_S = 15           # no new picture for this long: the stream is opened again
IDLE_FPS = 3           # frames analysed a second while nobody watches: enough for the counts and the views
SHOW_LAG_S = 0.3       # a frame is shown this long after it is read (until measured), so that its analyses are ready
SHOW_LAG_MIN, SHOW_LAG_MAX = 0.1, 3.0   # bounds of that delay, which follows the measured time the analyses take
LAG_MIN_SAMPLES = 5    # analyses needed in the window to set it (a CPU makes about 1 a second)
LAG_MARGIN_S = 0.03    # the delay: 95 % of the frames of the last LAG_WINDOW_S covered in time, plus this
LAG_WINDOW_S = 10
LAG_EASE_S = 0.03      # the delay grows at once, shrinks by at most this each second (the video speeds up by 3 %)
HOLD_S = 0.15          # a frame whose next analysis is under way waits for it at most this long past its time
LATE_S = 3             # the reader this late on the video's clock (a stall): it starts its clock again
THUMB_S = 3            # a small still of the livecam for the camera list, this often
INPUT_ENV = "FLOWVIEW_LIVECAM_INPUT"   # 'onglet' (default): frames from the operator's tab; 'serveur': yt-dlp
TAB_MAX_BYTES = 4 * 1024 * 1024        # one frame sent by the page, JPEG: a 1920 px frame is about 300 kB
TAB_FPS = 12           # frames a second the page sends (live.html): what the detector analyses while watched
TAB_SHARING_S = 3      # a frame received within this many seconds: the tab is being shared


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


def tab_input() -> bool:
    """Whether the livecams come from the operator's shared tab (default) rather than from yt-dlp."""
    mode = os.environ.get(INPUT_ENV, "onglet").strip().lower() or "onglet"
    if mode not in ("onglet", "serveur"):
        raise ValueError(f"{INPUT_ENV}: 'onglet' (the browser's tab, by default) or 'serveur' (yt-dlp)")
    return mode == "onglet"


class TabFeed:
    """The frames of a livecam played in the operator's browser: the live page sends each one (JPEG) as the tab it
    shares plays. Read like an OpenCV capture by Live: read() gives each new frame once and ends the pass when none
    came for STALL_S or the page said the sharing stopped; the next frame received starts a new pass. Frames are
    decoded in memory and never written (conformite.md)."""

    def __init__(self):
        self.cond = threading.Condition()
        self.frame = None
        self.no = self.read_no = 0
        self.ended = True                                  # nothing shared yet
        self.times: deque = deque(maxlen=60)               # when the last frames came, for their pace
        self.last = 0.0

    def push(self, jpeg: bytes) -> bool:
        """A frame from the page. False if it is not an image."""
        import cv2
        import numpy as np
        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            return False
        with self.cond:
            if self.ended:                                 # a new pass: the pace is measured again
                self.ended = False
                self.times.clear()
            self.frame, self.no, self.last = frame, self.no + 1, time.perf_counter()
            self.times.append(self.last)
            self.cond.notify_all()
        return True

    def end(self) -> None:
        """The page stopped sharing: the pass ends now rather than after STALL_S."""
        with self.cond:
            self.ended = True
            self.cond.notify_all()

    def sharing(self) -> bool:
        return not self.ended and time.perf_counter() - self.last < TAB_SHARING_S

    def wait_ready(self, timeout: float) -> bool:
        """True once a pass has started (a frame came and was not read yet)."""
        with self.cond:
            return self.cond.wait_for(lambda: not self.ended and self.no > self.read_no, timeout)

    # -- what Live reads, as from cv2.VideoCapture ----------------------------------------------------------------
    def isOpened(self) -> bool:
        return True

    def read(self):
        with self.cond:
            self.cond.wait_for(lambda: self.no > self.read_no or self.ended, STALL_S)
            if self.ended or self.no <= self.read_no:
                self.ended = True
                return False, None
            self.read_no = self.no
            return True, self.frame

    def get(self, prop) -> float:
        import cv2
        with self.cond:
            if prop == cv2.CAP_PROP_FPS:
                span = self.times[-1] - self.times[0] if len(self.times) > 5 else 0
                return (len(self.times) - 1) / span if span > 0 else float(TAB_FPS)
            if self.frame is not None and prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT):
                return float(self.frame.shape[1] if prop == cv2.CAP_PROP_FRAME_WIDTH else self.frame.shape[0])
        return 0.0                                          # no time stamps: frames are read as they come

    def release(self) -> None:
        pass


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
    """Reads a stream in its own thread, at the video's own clock, and keeps its last few frames, numbered.

    A YouTube live comes in chunks of several seconds; read as they come, frames would arrive in bursts. With time
    stamps (CAP_PROP_POS_MSEC), each frame waits for its time: the frames come out as the video plays. A source without
    time stamps is read as fast as it gives frames. on_frame(no, frame) is called for each frame read."""

    def __init__(self, cap, keep: int = 120, on_frame=None):
        self.cap, self.buf, self.no, self.alive = cap, deque(maxlen=keep), 0, True
        self.on_frame = on_frame
        self.cond = threading.Condition()
        self.halt = threading.Event()
        self.thread = threading.Thread(target=self._read, name="flowview-live-read", daemon=True)
        self.thread.start()

    def _clock(self):
        """Seconds of video read so far, or None without time stamps."""
        get = getattr(self.cap, "get", None)
        if get is None:
            return None
        import cv2
        ms = get(cv2.CAP_PROP_POS_MSEC)
        return ms / 1000 if ms and ms > 0 else None

    def _read(self) -> None:
        t0 = v0 = None
        while not self.halt.is_set():
            ok, frame = self.cap.read()
            if ok:
                v = self._clock()
                if v is not None:
                    now = time.perf_counter()
                    if t0 is None or v < v0 or (now - t0) - (v - v0) > LATE_S:
                        t0, v0 = now, v                               # first frame, a jump or a stall: new clock
                    ahead = (v - v0) - (now - t0)
                    if ahead > 0 and self.halt.wait(ahead):
                        return
            with self.cond:
                if not ok:
                    self.alive = False
                    self.cond.notify_all()
                    return
                self.no += 1
                self.buf.append((self.no, frame))
                self.cond.notify_all()
            if self.on_frame is not None:
                self.on_frame(self.no, frame)

    def after(self, no: int, step: int = 1, timeout: float = STALL_S):
        """The frame `step` numbers after `no` (or the oldest kept, if that one is gone), with its number;
        (None, no) if the stream ended or stalled."""
        with self.cond:
            self.cond.wait_for(lambda: self.no >= no + step or not self.alive, timeout)
            if self.no <= no:
                return None, no
            target = min(max(no + step, self.buf[0][0]), self.no)
            return next((f, n) for n, f in self.buf if n >= target)

    def newest(self, no: int, timeout: float = STALL_S):
        """The newest frame read after `no`, with its number; (None, no) if the stream ended or stalled."""
        with self.cond:
            self.cond.wait_for(lambda: self.no > no or not self.alive, timeout)
            if self.no <= no:
                return None, no
            n, f = self.buf[-1]
            return f, n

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
        # a YouTube livecam: its video id, for the player the operator's browser plays; and, by default, the frames
        # of the tab the operator shares instead of the stream address YouTube refuses to the service
        self.youtube = self.source.removeprefix("youtube:") if self.source and self.source.startswith("youtube:") \
            else None
        self.tab = TabFeed() if self.youtube and tab_input() else None
        self.loop = self.is_file if loop is None else loop
        self.lock = threading.Lock()
        self.jpeg: bytes | None = None                                 # the last frame sent to the page
        self.thumb: bytes | None = None                                # a small still for the camera list
        self.shown = threading.Condition(self.lock)                    # a new frame for the page
        self.result: dict | None = None                                # the latest analysis, for the frames shown
        self.results: deque = deque(maxlen=90)     # the last analyses: each frame shown gets the one made on it or just before
        self.analysed_no = 0
        self.busy_no = 0                                               # the frame being analysed, 0 when none
        # frames waiting to be shown, display size: up to SHOW_LAG_MAX of a 30 frames a second video (only as many
        # as the delay needs are held: about 10 at 0.3 s)
        self.show_buf: deque = deque(maxlen=int(30 * (SHOW_LAG_MAX + HOLD_S + 0.5)))
        # latency, measured on the last frames: when each was read, how long after its reading an analysis was ready
        # on it (ready) or on a frame at or after it (cover: what a frame between two analyses waits for), and how
        # each frame shown was drawn
        self.read_at: deque = deque(maxlen=256)                        # (frame number, read time)
        self.lat: deque = deque(maxlen=900)                            # (time, frame, ready s, cover s, watched)
        self.shown_log: deque = deque(maxlen=900)                      # (time, frame, analysed before, after, shown s)
        self.jpeg_read: float | None = None                            # wall time the frame of self.jpeg was read
        self.jpeg_no = 0                                               # its number
        self._show: threading.Thread | None = None
        self.fps = 25.0
        self.show_lag = SHOW_LAG_S                                     # how long after its reading a frame is shown
        self.idle_fps = IDLE_FPS                                       # analyses a second while nobody watches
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
        self.state.update(view=None, views=[], present=None, groups=[], classes={})
        from app.inference import counted
        self.labels = counted()                       # the classes looked for: people, and those the settings add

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
        if self.tab is not None:
            self.tab.end()

    def snapshot(self) -> dict:
        with self.lock:
            out = dict(self.state)
        out["latency"] = self.latency()
        out["input"] = "onglet" if self.tab is not None else "serveur"
        out["sharing"] = self.tab is not None and self.tab.sharing()
        return out

    def _read_time(self, no: int) -> float | None:
        """When frame `no` was read (self.lock held)."""
        for n, t in reversed(self.read_at):
            if n == no:
                return t
            if n < no:
                return None
        return None

    def latency(self, window: float = 10.0) -> dict:
        """The last `window` seconds, in milliseconds: how long after its reading a frame's analysis is ready
        (ready_ms); how long a frame waits for an analysis made on it or after it (cover_ms, what the delay of the
        video follows); how long after its reading a frame is shown (shown_ms); the share of frames shown without the
        analysis after them (late_share: their boxes are pushed forward by each person's speed instead of placed
        between two analyses). None where nothing was measured."""
        now = time.perf_counter()
        with self.lock:
            lat = [(ready, cover) for t, _, ready, cover, _ in self.lat if now - t < window]
            shown = [(no, b, a, d) for t, no, b, a, d in self.shown_log if now - t < window]
        late = [a is None and b != no for no, b, a, _ in shown]

        def ms(xs, q):
            xs = sorted(xs)
            return None if not xs else round(1000 * xs[min(len(xs) - 1, int(q * len(xs)))])

        def dist(xs):
            return {"p50": ms(xs, 0.5), "p95": ms(xs, 0.95), "n": len(xs)}
        return {"ready_ms": dist([r for r, _ in lat]), "cover_ms": dist([c for _, c in lat]),
                "shown_ms": dist([d for *_, d in shown]),
                "late_share": None if not late else round(sum(late) / len(late), 3),
                "show_lag_ms": round(1000 * self.show_lag)}

    def _run(self) -> None:
        import cv2
        wait, counter = self.retry_s, None
        try:
            if self.tab is not None:
                self._run_tab()
                return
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

    def _run_tab(self) -> None:
        """The livecam from the operator's shared tab: each sharing is one pass; between two, the counts wait. The
        totals carry over from one sharing to the next, as across a reconnection."""
        counter = None
        while not self._stop.is_set():
            if not self.tab.wait_ready(1.0):
                continue
            try:
                counter = self._analyse(self.tab, counter)
            except Exception as e:  # noqa: BLE001 - the live page shows the error instead of a frozen picture
                with self.lock:
                    self.state["error"] = "Arrêt du direct : les images de l'onglet n'ont pas pu être analysées."
                print(f"live {self.key} stopped: {type(e).__name__}", flush=True)
                return

    @property
    def watched(self) -> bool:
        return self.viewers > 0

    def _frames(self, cap, fps: float):
        """(frame, number) to analyse. A file plays at its own speed, skipping what the detector could not keep up
        with; a stream gives its newest frame each time the detector is free, every frame it can while someone
        watches, IDLE_FPS a second otherwise."""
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
                self._offer(no, frame)
                yield frame, no
                for _ in range(int(((time.perf_counter() - t_start) - video_t) * fps)):
                    if not cap.grab():
                        return
                    video_t, no = video_t + 1 / fps, no + 1
            return
        recent = Recent(cap, keep=max(8, int(fps)), on_frame=self._offer)
        try:
            no, t_last = 0, 0.0
            while not self._stop.is_set():
                if not self.watched:                                    # nobody looks: a few frames a second
                    wait = 1 / self.idle_fps - (time.perf_counter() - t_last)
                    if wait > 0 and self._stop.wait(wait):
                        return
                t_last = time.perf_counter()
                frame, no = recent.newest(no)
                if frame is None:
                    return
                yield frame, no
        finally:
            recent.close()

    def _detect(self, frame) -> tuple[list, list]:
        """(confidence, box) of the people in a frame, for the tracker, and (label, confidence, box) of the other
        classes counted (configs/detector.json, `counted`). Detectors without the video path (tests) get a picture."""
        from app.inference import PEOPLE
        if hasattr(self.detector, "objects"):
            found = self.detector.objects(frame, self.labels)
        elif hasattr(self.detector, "people"):
            found = [(PEOPLE, c, b) for c, b in self.detector.people(frame)]
        else:
            import cv2
            from PIL import Image
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            found = [(label, c, b) for label, c, b in self.detector.detect(img) if label in self.labels]
        return ([(c, tuple(b)) for label, c, b in found if label == PEOPLE],
                [(label, c, tuple(b)) for label, c, b in found if label != PEOPLE])

    def _analyse(self, cap, counter):
        """One pass on an open source, until it ends. Returns the line counter, whose totals carry over."""
        import cv2

        from flowview.track import CameraMotion, LineCounter, Tracker
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        self.fps = fps if 1 <= fps <= 120 else 25.0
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
        t_rate, n_rate, last_no, t_thumb = time.perf_counter(), 0, 0, 0.0
        for frame, no in self._frames(cap, fps):
            self.busy_no = no
            dets, others = self._detect(frame)
            if motion is not None:
                moving = motion.update(frame)
                if motion.cut:
                    tracker.clear()             # another view: nobody carries over
                else:
                    tracker.pan(motion.dx, motion.dy)   # the camera turns: the tracks turn with the scene
                if moving and not was_moving:
                    counter.forget(set())       # the sides seen before the move mean nothing after it
                was_moving = moving
            tracks = tracker.step(dets, gap=max(1, no - last_no))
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
            key = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
            if key != self._minute:
                self._save()
                self._minute, self._acc = key, {"f0": counter.forward, "b0": counter.backward, "max": 0, "sum": 0,
                                                "n": 0, "still": 0}
            acc = self._acc
            acc.update(max=max(acc["max"], len(tracks)), sum=acc["sum"] + len(tracks), n=acc["n"] + 1,
                       f=counter.forward, b=counter.backward, still=acc["still"] + (not moving))
            if time.perf_counter() - t_thumb > THUMB_S:
                t_thumb = time.perf_counter()
                small = cv2.resize(frame, (480, round(frame.shape[0] * 480 / frame.shape[1])), interpolation=cv2.INTER_AREA)
                ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if ok:
                    self.thumb = buf.tobytes()
            n_rate += 1
            t_done = time.perf_counter()
            result = {"no": no, "w": frame.shape[1], "moving": moving, "line": (counter.a, counter.b),
                      "tracks": [(t.box, t.velocity, t.conf, t.id) for t in tracks], "others": others}
            with self.lock:
                prev = self.analysed_no
                self.result, self.analysed_no, self.busy_no = result, no, 0
                self.results.append(result)
                t_read = self._read_time(no)
                # this analysis covers the frames read since the one before: the first of them waited the longest
                t_first = self._read_time(prev + 1) if 0 < prev < no else None
                if t_read is not None:
                    self.lat.append((t_done, no, t_done - t_read, t_done - (t_first or t_read), self.watched))
                if time.perf_counter() - t_rate >= 2:           # the pace of the last two seconds
                    self.state["analysed_per_s"] = round(n_rate / (time.perf_counter() - t_rate), 1)
                    t_rate, n_rate = time.perf_counter(), 0
                self.state.update(people=len(tracks), forward=counter.forward, backward=counter.backward, moving=moving,
                                  classes={k: sum(o[0] == k for o in others) for k in dict.fromkeys(o[0] for o in others)})
                if self.book is not None:
                    now = time.time()
                    self.state.update(view=None if view is None else {"id": view["id"], "name": view["name"],
                                                                      "group": view["group"]},
                                      views=self.book.summary(now), present=self.book.present(now),
                                      groups=self.book.groups(now))
                self.shown.notify_all()                         # the frame waiting for this analysis may go
        if view is not None:
            self._end_stop(view, seen, since)
        return counter

    # -- the video sent to the page, while someone watches ------------------------------------------------------
    def _offer(self, no: int, frame) -> None:
        """Called for every frame read: its read time noted, and the frame kept, at display size, for the frames shown,
        while someone watches."""
        t_read = time.perf_counter()
        with self.lock:
            self.read_at.append((no, t_read))
        if not self.watched:
            return
        import cv2
        if frame.shape[1] > DISPLAY_WIDTH:
            frame = cv2.resize(frame, (DISPLAY_WIDTH, round(frame.shape[0] * DISPLAY_WIDTH / frame.shape[1])),
                               interpolation=cv2.INTER_AREA)
        with self.lock:
            self.show_buf.append((no, frame, t_read))
            self.shown.notify_all()

    def _tune_lag(self) -> None:
        """The delay of the video shown: 95 % of the frames of the last LAG_WINDOW_S had an analysis made on them or
        after them in time, plus a margin; measured while someone watches (the detector then runs at full pace). It
        grows at once (the video holds still for that long, once) and shrinks slowly. self.lock held."""
        now = time.perf_counter()
        cover = sorted(c for t, _, _, c, watched in self.lat if watched and now - t < LAG_WINDOW_S)
        if len(cover) < LAG_MIN_SAMPLES:
            return
        target = min(SHOW_LAG_MAX, max(SHOW_LAG_MIN, cover[int(0.95 * len(cover))] + LAG_MARGIN_S))
        self.show_lag = target if target > self.show_lag else max(target, self.show_lag - LAG_EASE_S)

    def _show_loop(self) -> None:
        """Every frame read, in order and at the pace it was read, self.show_lag later, with the boxes of the analysis
        made on it, or placed between the analyses just before and just after it. A frame whose next analysis is under
        way waits for it, at most HOLD_S; without it, the boxes are pushed forward by each person's speed. A frame
        that comes too late is dropped, so that the video never drifts behind. Stops when the last viewer leaves."""
        import cv2
        t_tune = 0.0
        try:
            while not self._stop.is_set():
                with self.lock:
                    if self.viewers <= 0:
                        return
                    if time.perf_counter() - t_tune >= 1:
                        t_tune = time.perf_counter()
                        self._tune_lag()
                    if not self.show_buf:
                        self.shown.wait(0.5)
                        continue
                    no, frame, t_read = self.show_buf[0]
                    due = t_read + self.show_lag - time.perf_counter()
                    if due > 0:
                        self.shown.wait(due)
                        continue
                    result, after = results_around(self.results, no)
                    if result is not None and result["no"] != no and after is None and self.busy_no \
                            and -due < HOLD_S:
                        self.shown.wait(HOLD_S + due)          # the next analysis is under way: wait for it, a little
                        continue
                    self.show_buf.popleft()
                    if due < -0.5 and self.show_buf:            # late: the next one is shown instead
                        continue
                    now = time.perf_counter()
                    self.shown_log.append((now, no, None if result is None else result["no"],
                                           None if after is None else after["no"], now - t_read))
                out = draw_result(frame, result, no, after)
                ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ok:
                    with self.lock:
                        self.jpeg = buf.tobytes()
                        self.jpeg_read = time.time() - (time.perf_counter() - t_read)
                        self.jpeg_no = no
                        self.shown.notify_all()
        finally:
            with self.lock:
                self.show_buf.clear()
                self._show = None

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
            if self._show is None:
                self._show = threading.Thread(target=self._show_loop, name=f"flowview-show-{self.key}", daemon=True)
                self._show.start()
            return True

    def frames(self):
        """MJPEG: every frame shown, as the video plays. Call open_stream() first; leaving frees the seat."""
        last, sent = None, 0.0
        try:
            while not self._stop.is_set():
                with self.lock:
                    if self.jpeg is last and time.monotonic() - sent < 2:
                        self.shown.wait(0.5)
                    jpeg, running, read, no = self.jpeg, self.state["running"], self.jpeg_read, self.jpeg_no
                if not running and self._thread is not None and not self._thread.is_alive():
                    break                                   # the video ended: free the seat
                # a new frame, or the same one every 2 s, so that a viewer who left is noticed
                if jpeg is not None and (jpeg is not last or time.monotonic() - sent > 2):
                    last, sent = jpeg, time.monotonic()
                    # X-Frame, X-Read-Time: the frame's number and when it was read (Unix time), to measure the delay
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nX-Frame: %d\r\nX-Read-Time: %.3f\r\n\r\n"
                           % (no, read or 0)) + jpeg + b"\r\n"
        finally:
            with self.lock:
                self.viewers -= 1
                self.shown.notify_all()


def result_for(results, no: int) -> dict | None:
    """The analysis to draw on frame `no`: the one made on that frame or the closest before it. The frames shown are
    a fraction of a second behind the newest one, which the analysis works on: drawing the latest analysis would put
    each box where the person will be that much later (seen live on 17/12, ADR 0058)."""
    best = None
    for r in results:
        if r["no"] <= no and (best is None or r["no"] > best["no"]):
            best = r
    if best is None and results:                  # nothing that old any more: the oldest one, moved back
        best = min(results, key=lambda r: r["no"])
    return best


def results_around(results, no: int) -> tuple[dict | None, dict | None]:
    """The analyses to draw frame `no` with: the one made on it or the closest before it (result_for), and, when
    that one is not on this very frame, the closest made after it (None if none is ready yet)."""
    before = result_for(results, no)
    if before is None or before["no"] >= no:
        return before, None
    after = None
    for r in results:
        if r["no"] > no and (after is None or r["no"] < after["no"]):
            after = r
    return before, after


def certainty_bgr(conf: float) -> tuple[int, int, int]:
    """The model's certainty as a colour, same scale as the page (static/js/viewer.js): red at 0.15, green at 0.9."""
    import colorsys
    f = max(0.0, min(1.0, (conf - 0.15) / 0.75))
    r, g, b = colorsys.hls_to_rgb(f / 3, 0.55 - 0.13 * f, 0.85 - 0.15 * f)
    return int(b * 255), int(g * 255), int(r * 255)


def boxes_at(result: dict | None, no: int, after: dict | None = None) -> list[tuple[tuple, float]]:
    """(box, confidence) of each person on frame `no`, in the analysed frame's pixels. A person on both the analysis
    before and the one after is placed between the two, in proportion to the frames elapsed. A person on one of them
    only is moved by their speed (at most 6 frames), and drawn only on the half of the interval closest to that
    analysis: someone the tracker lost and found again under a new number is on both sides, once under each number,
    and would be drawn twice. Tracks are (box, velocity, confidence[, id]).

    Measured on a test video whose motion is known to the pixel (a slide across a crowd of Arcabulle, up to 17 px a
    frame, 9 analyses a second): boxes more than 5 px off fell from 22 % to 8 %. What remains comes from the tracker
    giving a number to a neighbour in a dense crowd (5 to 11 % of the numbers between two analyses)."""
    if result is None:
        return []
    later = {t[3]: t for t in after["tracks"] if len(t) > 3} if after is not None and after["no"] > result["no"] else {}
    f = (no - result["no"]) / (after["no"] - result["no"]) if later else 0.0
    out, placed = [], set()

    def moved(box, v, frames):
        ahead = max(-6, min(6, frames))
        return tuple(c + v[i % 2] * ahead for i, c in enumerate(box))
    for t in result["tracks"]:
        box, v, conf = t[:3]
        tid = t[3] if len(t) > 3 else None
        if tid is not None and tid in later:
            b2, _, c2 = later[tid][:3]
            out.append((tuple(a + f * (b - a) for a, b in zip(box, b2)), conf + f * (c2 - conf)))
            placed.add(tid)
        elif f < 0.5:
            out.append((moved(box, v, no - result["no"]), conf))
    for tid, t in later.items():                         # seen on the analysis after only: moved back to this frame
        if tid not in placed and f >= 0.5:
            out.append((moved(t[0], t[1], no - after["no"]), t[2]))
    return out


def draw_result(frame, result: dict | None, no: int, after: dict | None = None):
    """A frame shown with its analysis: one thin box per person, where boxes_at places them on this frame, its colour
    the model's certainty (ADR 0058). Nothing else is drawn: the counting line and the trails told the operator
    nothing."""
    import cv2
    if result is None:
        return frame
    out = frame.copy()
    k = frame.shape[1] / result["w"]                        # analysis on the full frame, display at 1280 px
    for (x0, y0, x1, y1), conf in boxes_at(result, no, after):
        cv2.rectangle(out, (int(x0 * k), int(y0 * k)), (int(x1 * k), int(y1 * k)), certainty_bgr(conf), 1, cv2.LINE_AA)
    # the other classes (not followed from frame to frame): as on the closest analysis, dashed, with their name
    near = after if after is not None and no - result["no"] > after["no"] - no else result
    for label, conf, (x0, y0, x1, y1) in near.get("others", []):
        dashed_rect(out, (int(x0 * k), int(y0 * k)), (int(x1 * k), int(y1 * k)), certainty_bgr(conf))
        cv2.putText(out, label, (int(x0 * k), max(10, int(y0 * k) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                    certainty_bgr(conf), 1, cv2.LINE_AA)
    return out


def dashed_rect(img, p0: tuple[int, int], p1: tuple[int, int], colour, dash: int = 5) -> None:
    """A thin dashed rectangle: the boxes of the classes other than people (same as the webcam images)."""
    import cv2
    (x0, y0), (x1, y1) = p0, p1
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        n = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) // dash))
        for i in range(0, n, 2):
            s, e = i / n, min(1.0, (i + 1) / n)
            cv2.line(img, (round(a[0] + (b[0] - a[0]) * s), round(a[1] + (b[1] - a[1]) * s)),
                     (round(a[0] + (b[0] - a[0]) * e), round(a[1] + (b[1] - a[1]) * e)), colour, 1, cv2.LINE_AA)
