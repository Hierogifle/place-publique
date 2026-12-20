"""Collect a varied sample of archive images to look for new classes (snow groomers, snowmobiles...).

Machines are out when the slopes are closed, so most of the slots are early in the morning and at the end of the day,
over the whole last season and the start of this one. Same source and same pace as the reference set
(flowview/reference/collect.py): the day index the official viewer loads, one request at a time, 5 s apart.
Vanoise Express is left out: it films the valley from far away.

Images go to data/discovery/images/<camera>_<YYYYMMDD>-<HHMM>.jpg (local time), never to Git. Can be run again: what is
already there is skipped. The log is data/discovery/collect_log.csv.

    python scripts/collect_discovery.py                                        # the varied sample, all cameras
    python scripts/collect_discovery.py 2025-12-16 2026-04-24 2 SnowPark Grizzly   # one day in 2 of a period, these cameras
    python scripts/collect_discovery.py 2026-03-29 2026-04-24 3 --slots=07:10,18:40,19:10   # at these hours only

Groomers work before opening and after closing. Headlights at night only give a glare: take the hours of twilight, which
move with the season (07:40-08:05 in January, until 19:40 in April).
"""
from __future__ import annotations

import csv
import json
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.service import LOCAL_TZ, NOT_COUNTED, VIEWER_LAST_UPDATE
from app.station import WEBCAMS
from scripts.backfill_history import DAY_INDEX, DELAY_S, get

OUT = ROOT / "data" / "discovery"
# spread over the season, in an order that keeps a partial run varied too
DAYS = ["2026-02-18", "2025-12-20", "2026-03-14", "2026-12-17", "2026-01-10", "2026-04-08", "2026-02-04", "2026-01-28",
        "2026-12-13", "2026-03-05", "2026-01-03", "2026-02-25", "2026-03-25", "2026-02-10", "2026-01-17"]
SLOTS = [8 * 60, 8 * 60 + 40, 13 * 60, 17 * 60, 17 * 60 + 40]      # local minutes since midnight
MAX_GAP = 25                                                        # minutes between a slot and the image taken for it


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def main() -> None:
    days, cameras, slots = [date.fromisoformat(d) for d in DAYS], [], SLOTS
    args = [a for a in sys.argv[1:] if not a.startswith("--slots=")]
    for a in sys.argv[1:]:
        if a.startswith("--slots="):
            slots = [int(s[:2]) * 60 + int(s[3:]) for s in a.removeprefix("--slots=").split(",")]
    if args:
        first, last, step, cameras = date.fromisoformat(args[0]), date.fromisoformat(args[1]), int(args[2]), args[3:]
        days = [first + timedelta(n) for n in range(0, (last - first).days + 1, step)]
        unknown = set(cameras) - {cam["name"] for cam in WEBCAMS}
        if unknown:
            raise SystemExit(f"unknown camera: {', '.join(sorted(unknown))}")
    images = OUT / "images"
    images.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "collect_log.csv"
    new = not log_path.exists()
    with log_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["when", "camera", "day", "slot", "status", "file", "detail"])

        def log(*row) -> None:
            w.writerow([datetime.now().isoformat(timespec="seconds"), *row])
            f.flush()

        for day in days:
            for cam in WEBCAMS:
                if cam["name"] in NOT_COUNTED or (cameras and cam["name"] not in cameras):
                    continue
                m = VIEWER_LAST_UPDATE.match(cam["url"])
                try:
                    index = json.loads(get(DAY_INDEX.format(path=m.group(1), cam=m.group(2), day=day.isoformat())))
                except Exception as e:  # noqa: BLE001 - one silent day must not stop the others
                    log(cam["name"], day, "", "index_error", "", str(e)[:200])
                    time.sleep(DELAY_S)
                    continue
                time.sleep(DELAY_S)
                shots = []
                for img in index.get("images", []):
                    if img.get("stamp"):
                        t = datetime.strptime(img["stamp"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).astimezone(LOCAL_TZ)
                    else:                                            # 2025-12-29 has no stamps, only the local hour
                        t = datetime.strptime(f"{day} {img['hour_folder']}", "%Y-%m-%d %H%M").replace(tzinfo=LOCAL_TZ)
                    if t.date() == day and img.get("url_mega"):
                        shots.append((t.hour * 60 + t.minute, t, img["url_mega"]))
                for slot in slots:
                    if not shots:
                        log(cam["name"], day, slot, "no_image", "", "")
                        continue
                    minute, t, url = min(shots, key=lambda s: abs(s[0] - slot))
                    if abs(minute - slot) > MAX_GAP:
                        log(cam["name"], day, slot, "no_image", "", f"closest {abs(minute - slot)} min away")
                        continue
                    path = images / f"{slug(cam['name'])}_{t:%Y%m%d-%H%M}.jpg"
                    if path.exists():
                        continue
                    try:
                        data = get(url)
                        tmp = path.with_suffix(".part")
                        tmp.write_bytes(data)
                        tmp.replace(path)                            # a reader never sees half an image
                        log(cam["name"], day, slot, "ok", path.name, len(data))
                    except Exception as e:  # noqa: BLE001
                        log(cam["name"], day, slot, "image_error", "", str(e)[:200])
                    time.sleep(DELAY_S)
    print("done", len(list(images.glob("*.jpg"))), "images")


if __name__ == "__main__":
    main()
