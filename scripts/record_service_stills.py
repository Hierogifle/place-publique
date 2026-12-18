"""Stop-gap recording: keep the small stills (480 px wide) the running FlowView service makes of each livecam.

Used while YouTube refuses new stream addresses (scripts/record_livecams.py waits for it): the service's connections,
opened before, still give frames. Every few seconds the still of each livecam is fetched from the service
(/live/<key>/still.jpg) and written, when it changed, to data/recordings/_service-480/<livecam>/<YYYY-MM-DD>/<HHMMSS>.jpg.
Journal: data/recordings/_service-480/log.csv. Stops at --until or under --min-free-gb of free disk space.

    .venv/Scripts/python.exe scripts/record_service_stills.py --until 2026-12-21T08:00 --base http://127.0.0.1:5100
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "recordings" / "_service-480"
KEYS = ("vagere", "arc-2000", "varet")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--until", required=True, help="local time to stop, e.g. 2026-12-21T08:00")
    ap.add_argument("--base", default="http://127.0.0.1:5100", help="the running FlowView service")
    ap.add_argument("--every", type=float, default=5.0)
    ap.add_argument("--min-free-gb", type=float, default=40.0)
    a = ap.parse_args()
    until = datetime.fromisoformat(a.until)
    OUT.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "log.csv"
    new = not log_path.exists()
    f = log_path.open("a", newline="", encoding="utf-8")
    w = csv.writer(f)
    if new:
        w.writerow(["utc", "local", "livecam", "status", "file", "bytes"])

    def log(key: str, status: str, file: str = "", size: int | str = "") -> None:
        now = datetime.now(UTC)
        w.writerow([now.isoformat(timespec="seconds"), now.astimezone().isoformat(timespec="seconds"),
                    key, status, file, size])
        f.flush()

    last: dict[str, str] = {}
    failing: dict[str, str] = {}
    log("all", "start")
    next_t = time.monotonic()
    while datetime.now() < until:
        if shutil.disk_usage(OUT).free / 1e9 < a.min_free_gb:
            log("all", "disk_low_stop")
            break
        for key in KEYS:
            try:
                with urllib.request.urlopen(f"{a.base}/live/{key}/still.jpg", timeout=10) as r:
                    data = r.read()
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                status = f"fetch_failed:{type(e).__name__}"
                if failing.get(key) != status:                     # log a failure once, not every 5 s
                    log(key, status)
                    failing[key] = status
                continue
            if failing.pop(key, None):
                log(key, "fetch_ok_again")
            digest = hashlib.sha1(data).hexdigest()
            if last.get(key) == digest:                            # the service has not made a new still
                continue
            last[key] = digest
            now = datetime.now()
            day = OUT / key / now.strftime("%Y-%m-%d")
            day.mkdir(parents=True, exist_ok=True)
            path = day / f"{now.strftime('%H%M%S')}.jpg"
            path.write_bytes(data)
            log(key, "saved", str(path.relative_to(OUT)).replace("\\", "/"), len(data))
        next_t += a.every
        time.sleep(max(0.0, next_t - time.monotonic()))
    log("all", "stop")


if __name__ == "__main__":
    main()
