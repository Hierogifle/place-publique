"""Live mode (ADR 0049): follow people on a video and count passages across a line, as the video plays.

The source is set by whoever runs the service, never by a web form: FLOWVIEW_VIDEO is a video file (replayed in a
loop at its own speed) or a stream address OpenCV can read (RTSP, HLS) that the station has allowed. FLOWVIEW_LINE
places the counting line, as fractions of width and height ("x0,y0,x1,y1").

When the detector is slower than the video, frames are skipped to stay on time: the picture shown is always the
present. Track numbers live in memory only and are not drawn; only counts per minute reach the database
(table live_minutes). Frames are shown and never written (conformite.md).
"""
from __future__ import annotations

import os
import threading
import time
from datetime import UTC, datetime

from app import db

# flowview.track (numpy, scipy, OpenCV) is imported only when a video source is set: the service runs without them.


def parse_line(text: str | None) -> tuple[float, float, float, float]:
    vals = tuple(float(v) for v in (text or "0.05,0.6,0.95,0.6").split(","))
    if len(vals) != 4 or not all(0 <= v <= 1 for v in vals):
        raise ValueError("FLOWVIEW_LINE: four fractions between 0 and 1, x0,y0,x1,y1")
    return vals


MAX_VIEWERS = 3        # each open stream holds one of the server's 8 threads; the measures need the rest


class Live:
    def __init__(self, con, detector, source: str | None = None, line: str | None = None, loop: bool | None = None):
        self.con, self.detector = con, detector
        self.source = source if source is not None else os.environ.get("FLOWVIEW_VIDEO")
        self.line = parse_line(line if line is not None else os.environ.get("FLOWVIEW_LINE"))
        self.directions = ("", "")                                     # ('vers la gauche', 'vers la droite')...
        if self.source:
            from flowview.track import LineCounter
            x0, y0, x1, y1 = self.line
            self.directions = LineCounter((x0, y0), (x1, y1)).directions()
        self.is_file = bool(self.source and "://" not in self.source)
        self.loop = self.is_file if loop is None else loop
        self.lock = threading.Lock()
        self.jpeg: bytes | None = None
        self.state = {"running": False, "people": 0, "forward": 0, "backward": 0, "analysed_per_s": None,
                      "error": None, "started_utc": None}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.viewers = 0

    @property
    def configured(self) -> bool:
        return bool(self.source)

    def start(self) -> None:
        if not self.configured or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="flowview-live", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def snapshot(self) -> dict:
        with self.lock:
            return dict(self.state)

    def _run(self) -> None:
        import cv2
        from PIL import Image

        from flowview.track import LineCounter, Tracker, draw
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            with self.lock:
                self.state["error"] = "La source vidéo ne s'ouvre pas."
            return
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        x0, y0, x1, y1 = self.line
        counter = LineCounter((x0 * w, y0 * h), (x1 * w, y1 * h))
        keep = max(int(fps), 8)                                         # a track survives one second unseen
        tracker = Tracker(max_lost=keep)
        with self.lock:
            self.state.update(running=True, started_utc=datetime.now(UTC).isoformat(timespec="seconds"))
        t_start, done, minute, acc = time.perf_counter(), 0, None, None
        t_run = t_start                                                 # for the analysis rate
        video_t = 0.0                                                   # seconds of video consumed
        frame_no = last_no = 0                                          # video frames read, and at the last analysis
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    if self.loop:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        tracker, video_t = Tracker(max_lost=keep), 0.0  # a new pass: nobody carries over
                        frame_no = last_no = 0
                        counter.forget(set())
                        t_start = time.perf_counter()
                        continue
                    break
                video_t += 1 / fps
                frame_no += 1
                if self.is_file:                                        # a file plays at its own speed
                    ahead = video_t - (time.perf_counter() - t_start)
                    if ahead > 0:
                        time.sleep(ahead)
                img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                dets = [(c, tuple(b)) for label, c, b in self.detector.detect(img) if label == "personne"]
                tracks = tracker.step(dets, gap=frame_no - last_no)
                last_no = frame_no
                counter.update(tracks)
                counter.forget({t.id for t in tracker.tracks})
                ok, buf = cv2.imencode(".jpg", draw(frame, tracks, counter, len(tracks), label=False),
                                       [cv2.IMWRITE_JPEG_QUALITY, 80])
                done += 1
                now = datetime.now(UTC)
                key = now.strftime("%Y-%m-%dT%H:%M")
                if key != minute:
                    self._save(minute, acc)
                    minute, acc = key, {"f0": counter.forward, "b0": counter.backward, "max": 0, "sum": 0, "n": 0}
                acc.update(max=max(acc["max"], len(tracks)), sum=acc["sum"] + len(tracks), n=acc["n"] + 1,
                           f=counter.forward, b=counter.backward)
                with self.lock:
                    self.jpeg = buf.tobytes() if ok else self.jpeg
                    self.state.update(people=len(tracks), forward=counter.forward, backward=counter.backward,
                                      analysed_per_s=round(done / (time.perf_counter() - t_run), 2))
                if self.is_file:                                        # skip what the detector could not keep up with
                    late = (time.perf_counter() - t_start) - video_t
                    for _ in range(int(late * fps)):
                        if not cap.grab():
                            break
                        video_t += 1 / fps
                        frame_no += 1
                else:                                                   # a stream: drop buffered frames
                    if cap.grab():
                        frame_no += 1
        except Exception as e:  # noqa: BLE001 - the live page shows the error instead of a frozen picture
            with self.lock:
                self.state["error"] = "Arrêt du direct : la vidéo n'a pas pu être lue ou analysée."
            print(f"live mode stopped: {type(e).__name__}", flush=True)     # no message: it may quote the address
        finally:
            self._save(minute, acc)
            cap.release()
            with self.lock:
                self.state["running"] = False

    def _save(self, minute: str | None, acc: dict | None) -> None:
        if minute and acc and acc["n"]:
            db.add_live_minute(self.con, self.source, minute + ":00+00:00", acc["f"] - acc["f0"], acc["b"] - acc["b0"],
                               acc["max"], acc["sum"] / acc["n"])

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
