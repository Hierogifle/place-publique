"""Record the station's YouTube livecams, one still every few seconds, day and night, until a set time.

The stills feed the search for new classes (snow groomers, snowmobiles...) and their annotation: they are written to
data/recordings/<livecam>/<YYYY-MM-DD>/<HHMMSS>.jpg (local time), never to Git (the repository is public).
Every still, reconnection and error goes to data/recordings/log.csv (utc, local, livecam, status, file, bytes, note).

The streams are read the way the service reads them (app.live): yt-dlp gives the live's HLS address, OpenCV reads it
at the video's own clock (app.live.Recent). Each livecam has its own thread: one cut stream does not stop the others.
A stream that ends or stalls is opened again, with a fresh address, after 5 s then longer waits. When YouTube refuses
to give an address (it may ask to "confirm you're not a bot" for a while), the waits grow up to 15 min: a few calm
tries an hour, until it gives one again. A working connection is kept as long as it gives frames.
Recording stops at --until, or cleanly when free disk space falls under --min-free-gb.
While it runs, Windows is asked not to go to sleep (SetThreadExecutionState).

    .venv/Scripts/python.exe scripts/record_livecams.py --until 2026-12-21T08:00
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.live import LIVECAMS, Recent, resolve

OUT = ROOT / "data" / "recordings"
MAX_WAIT_S = 900               # longest wait between two tries to open a livecam
STALL_S = 30                   # no new frame for this long: the stream is opened again


class Log:
    """The CSV journal, shared by the threads."""

    def __init__(self, path: Path):
        self.lock = threading.Lock()
        new = not path.exists()
        self.f = path.open("a", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        if new:
            self.w.writerow(["utc", "local", "livecam", "status", "file", "bytes", "note"])
            self.f.flush()

    def __call__(self, cam: str, status: str, file: str = "", size: int | str = "", note: str = "") -> None:
        now = datetime.now(UTC)
        row = [now.isoformat(timespec="seconds"), now.astimezone().isoformat(timespec="seconds"), cam, status,
               file, size, note]
        with self.lock:
            self.w.writerow(row)
            self.f.flush()
        if status != "saved":
            print(",".join(map(str, row)), flush=True)


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / 1e9


def record(key: str, source: str, every_s: float, quality: int, until: datetime, min_free: float,
           stop: threading.Event, log: Log) -> None:
    import cv2
    wait = 5.0
    while not stop.is_set() and datetime.now() < until:
        try:
            cap = cv2.VideoCapture(resolve(source))
        except Exception as e:  # noqa: BLE001 - YouTube refused or the network is down: try again later
            cap = None
            note = "not_a_bot_check" if "not a bot" in str(e) else type(e).__name__
            log(key, "resolve_failed", note=f"{note}; next try in {wait:.0f}s")
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
                log(key, "open_failed")
            if stop.wait(wait):
                return
            wait = min(wait * 2, MAX_WAIT_S)
            continue
        log(key, "opened")
        recent = Recent(cap, keep=8)
        no, saved, next_t = 0, 0, time.monotonic()
        try:
            while not stop.is_set() and datetime.now() < until:
                if stop.wait(max(0.0, next_t - time.monotonic())):
                    break
                next_t += every_s
                if next_t < time.monotonic():                       # fell behind (slow disk...): no catching up
                    next_t = time.monotonic() + every_s
                frame, no2 = recent.newest(no, timeout=STALL_S)
                if frame is None:
                    log(key, "stream_ended_or_stalled", note=f"{saved} saved on this connection")
                    break
                no = no2
                if free_gb(OUT) < min_free:
                    log(key, "disk_low_stop", note=f"{free_gb(OUT):.1f} GB free")
                    stop.set()
                    break
                now = datetime.now()
                day = OUT / key / now.strftime("%Y-%m-%d")
                day.mkdir(parents=True, exist_ok=True)
                path = day / f"{now.strftime('%H%M%S')}.jpg"
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
                if not ok:
                    log(key, "encode_failed")
                    continue
                path.write_bytes(buf.tobytes())
                saved += 1
                log(key, "saved", str(path.relative_to(OUT)).replace("\\", "/"), len(buf), f"{frame.shape[1]}x{frame.shape[0]}")
                wait = 5.0                                            # the stream works: short wait after a cut
        except Exception as e:  # noqa: BLE001 - never let one livecam's error end its recording
            log(key, "error", note=type(e).__name__)
        finally:
            recent.close()
            cap.release()
        if not stop.is_set() and datetime.now() < until and stop.wait(wait):
            return
    log(key, "thread_end")


def keep_awake(on: bool) -> None:
    """Ask Windows not to sleep while recording (the screen may still turn off)."""
    if sys.platform != "win32":
        return
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--until", required=True, help="local time to stop, e.g. 2026-12-21T08:00")
    ap.add_argument("--every", type=float, default=5.0, help="seconds between two stills of a livecam")
    ap.add_argument("--quality", type=int, default=90, help="JPEG quality")
    ap.add_argument("--min-free-gb", type=float, default=40.0, help="stop when free disk space falls under this")
    ap.add_argument("--livecams", default=",".join(LIVECAMS), help="keys among " + ", ".join(LIVECAMS))
    a = ap.parse_args()
    until = datetime.fromisoformat(a.until)
    keys = [k.strip() for k in a.livecams.split(",") if k.strip()]
    for k in keys:
        if k not in LIVECAMS:
            ap.error(f"unknown livecam {k!r}")
    OUT.mkdir(parents=True, exist_ok=True)
    log = Log(OUT / "log.csv")
    if free_gb(OUT) < a.min_free_gb:
        log("all", "disk_low_stop", note=f"{free_gb(OUT):.1f} GB free at start")
        return
    stop = threading.Event()
    keep_awake(True)
    log("all", "start", note=f"until {until.isoformat()} every {a.every}s q{a.quality} {free_gb(OUT):.0f} GB free")
    threads = [threading.Thread(target=record, name=f"rec-{k}", daemon=True,
                                args=(k, LIVECAMS[k]["source"], a.every, a.quality, until, a.min_free_gb, stop, log))
               for k in keys]
    for t in threads:
        t.start()
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(5)
    except KeyboardInterrupt:
        stop.set()
        for t in threads:
            t.join(timeout=40)
    finally:
        keep_awake(False)
        log("all", "stop", note=f"{free_gb(OUT):.1f} GB free")


if __name__ == "__main__":
    main()
