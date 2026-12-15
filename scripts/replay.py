"""Replay the reference images of one camera as if it were a live webcam (step 2 demo).

Each GET /cam.jpg returns the next image in shooting order, with its shooting time in the
X-Capture-Time header (UTC). POST /off makes the source fail (HTTP 503) until POST /on: this is how the
demo cuts the source and shows the gap. Images stay on this machine (127.0.0.1 by default; --host 0.0.0.0
only inside the Docker network of the demo).

    python scripts/replay.py ARC --port 8790        # then add http://127.0.0.1:8790/cam.jpg in FlowView
"""
from __future__ import annotations

import argparse
import http.server
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

IMAGES = Path("data/reference/images")


def shot_time(name: str) -> datetime:
    """ARC-11_20251231-1005.jpg -> 2025-12-31 10:05, Europe/Paris."""
    stamp = name.rsplit("_", 1)[1].removesuffix(".jpg")
    return datetime.strptime(stamp, "%Y%m%d-%H%M").replace(tzinfo=ZoneInfo("Europe/Paris"))


def playlist(prefix: str, folder: Path = IMAGES) -> list[Path]:
    return sorted(folder.glob(f"{prefix}-*.jpg"), key=lambda p: shot_time(p.name))


class Replay:
    def __init__(self, files: list[Path], loop: bool = True):
        self.files, self.loop, self.i, self.on = files, loop, 0, True
        self.lock = threading.Lock()

    def next(self) -> Path | None:
        with self.lock:
            if self.i >= len(self.files):
                if not self.loop:
                    return None
                self.i = 0
            p = self.files[self.i]
            self.i += 1
            return p


def handler(replay: Replay):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            if self.path.split("?")[0] != "/cam.jpg":
                return self.send_error(404)
            if not replay.on:
                return self.send_error(503, "source cut for the demo")
            p = replay.next()
            if p is None:
                return self.send_error(410, "end of replay")
            data = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Capture-Time", shot_time(p.name).astimezone(ZoneInfo("UTC")).isoformat())
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path in ("/off", "/on"):
                replay.on = self.path == "/on"
                self.send_response(204)
                self.end_headers()
            else:
                self.send_error(404)
    return H


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("prefix", help="camera prefix: ARC, GRZ or MTB")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--images", default=str(IMAGES), help="folder of the reference images")
    ap.add_argument("--no-loop", action="store_true")
    a = ap.parse_args()
    files = playlist(a.prefix, Path(a.images))
    if not files:
        raise SystemExit(f"no image {a.prefix}-*.jpg in {a.images}")
    print(f"{len(files)} images, http://{a.host}:{a.port}/cam.jpg", flush=True)
    http.server.ThreadingHTTPServer((a.host, a.port), handler(Replay(files, not a.no_loop))).serve_forever()


if __name__ == "__main__":
    main()
