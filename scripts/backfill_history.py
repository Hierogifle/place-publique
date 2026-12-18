"""Count the days the service did not see, from the official archive, so that each webcam has an expected day.

The service has measured since 16/12/2026; the station opened on 12/12. Without earlier days there is no expected
level, no standard deviation and no alert (ADR 0058). This script fills the gap the way ADR 0024 allows: for each
webcam and day, it fetches the day index the official viewer loads itself (app.webcam-hd.com/api/webcam/<camera>/
day/<date>), then each image of that index between 8:00 and 20:00, one request at a time, 5 s apart. Each image is
counted exactly as the service counts a live one (same detector, thresholds and checks) and stored as a measure at
its capture time. The image itself is not kept. A measure from the archive is marked attempts = 0.

One image per quarter of an hour is enough (--every 15, the default): the expected level is drawn every 15 min and
weighs the measures within 30 min, and it asks the archive three times fewer images than taking all of them.

Usage:
    python scripts/backfill_history.py data/app/station 2026-12-16 2026-12-15 2026-12-14 2026-12-13 2026-12-12
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import urllib.request
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image

from app import db
from app.inference import Detector, box_list, count, threshold
from app.service import LOCAL_TZ, VIEWER_LAST_UPDATE
from app.station import RETIRED
from flowview.integrity import is_doubled

DAY_INDEX = "https://app.webcam-hd.com/api/webcam/{path}/day/{day}?cam={cam}"
USER_AGENT = "FlowView-school-project/0.1 (pedagogical use, few images)"
DELAY_S = 5                    # ADR 0024: one request at a time, at least 5 s apart
FIRST, LAST = 8 * 60, 20 * 60  # the operating day shown on the pages
NEAR_S = 10 * 60               # an image within 10 min of a measure already stored is not counted again

Image.MAX_IMAGE_PIXELS = 200_000_000     # the archive's 'mega' panoramas reach about 75 Mpx


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data", type=Path)
    ap.add_argument("days", nargs="+", type=date.fromisoformat)
    ap.add_argument("--cameras", nargs="*", help="names; default every active webcam")
    ap.add_argument("--every", type=int, default=15, help="minutes: at most one image per slot of that length")
    a = ap.parse_args()
    con = db.connect(a.data / "flowview.sqlite")
    log_path = a.data / "backfill_log.csv"
    new_log = not log_path.exists()
    log = open(log_path, "a", newline="", encoding="utf-8")  # noqa: SIM115 - flushed after every line, closed at the end
    w = csv.writer(log)
    if new_log:
        w.writerow(["when", "camera", "captured_utc", "status", "total", "detail"])
    detector = Detector()
    cams = [c for c in db.cameras(con) if c["active"] and c["name"] not in RETIRED
            and (not a.cameras or c["name"] in a.cameras)]
    for day in a.days:
        for cam in cams:
            m = VIEWER_LAST_UPDATE.match(cam["url"])
            if not m:
                continue
            known = [datetime.fromisoformat(x["captured_utc"] or x["fetched_utc"]) for x in db.measures(con, cam["id"], 40_000)]
            try:
                index = json.loads(get(DAY_INDEX.format(path=m.group(1), cam=m.group(2), day=day.isoformat())))
            except Exception as e:  # noqa: BLE001
                w.writerow([datetime.now().isoformat(timespec="seconds"), cam["name"], "", "index_error", "", str(e)[:200]])
                log.flush()
                time.sleep(DELAY_S)
                continue
            time.sleep(DELAY_S)
            todo, slots = [], set()
            for img in sorted(index.get("images", []), key=lambda i: i.get("stamp", "")):
                t = datetime.strptime(img["stamp"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
                local = t.astimezone(LOCAL_TZ)
                if not FIRST <= local.hour * 60 + local.minute <= LAST or "url_mega" not in img:
                    continue
                if any(abs((k - t).total_seconds()) < NEAR_S for k in known):
                    continue
                slot = (local.hour * 60 + local.minute) // a.every
                if slot in slots:
                    continue
                slots.add(slot)
                todo.append((t, img["url_mega"]))
            print(f"{day} {cam['name']}: {len(todo)} images to count", flush=True)
            for t, url in todo:
                stamp = t.isoformat(timespec="seconds")
                try:
                    im = Image.open(io.BytesIO(get(url))).convert("RGB")
                except Exception as e:  # noqa: BLE001
                    w.writerow([datetime.now().isoformat(timespec="seconds"), cam["name"], stamp, "image_error", "", str(e)[:200]])
                    log.flush()
                    time.sleep(DELAY_S)
                    continue
                doubled, score, _ = is_doubled(im)
                if doubled:
                    db.add_measure(con, cam["id"], "no_data", error=f"Image mal assemblée (archive, score {score:.2f})",
                                   captured_utc=stamp, fetched_utc=stamp, attempts=0)
                    status, total = "doubled", ""
                else:
                    res = count(im, detector, cam["classes"], cam["zones_key"], threshold(cam["zones_key"], t.astimezone(LOCAL_TZ)))
                    db.add_measure(con, cam["id"], "ok", total=res.total, counts=res.counts, zones=res.zones,
                                   captured_utc=stamp, fetched_utc=stamp, attempts=0, boxes=box_list(res, im.size))
                    status, total = "ok", res.total
                w.writerow([datetime.now().isoformat(timespec="seconds"), cam["name"], stamp, status, total, f"{im.width}x{im.height}"])
                log.flush()
                print(f"  {t.astimezone(LOCAL_TZ):%d/%m %H:%M} {cam['name']}: {status} {total}", flush=True)
                time.sleep(DELAY_S)
    log.close()


if __name__ == "__main__":
    main()
