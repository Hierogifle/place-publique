"""SQLite storage: cameras and measures. A failed fetch is stored as `no_data` with no count, never as zero."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    zones_key TEXT,                      -- key in configs/zones_lesarcs.json, or NULL to count the whole image
    classes TEXT NOT NULL DEFAULT '["personne"]',
    interval_s INTEGER NOT NULL DEFAULT 300,
    active INTEGER NOT NULL DEFAULT 1,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS measures (
    id INTEGER PRIMARY KEY,
    camera_id INTEGER NOT NULL REFERENCES cameras(id),
    fetched_utc TEXT NOT NULL,           -- when the service asked for the image
    captured_utc TEXT,                   -- when the image was taken, if the source says so
    status TEXT NOT NULL CHECK (status IN ('ok', 'no_data')),
    total INTEGER,                       -- people counted; NULL when status = no_data
    counts TEXT,                         -- JSON {class: n}
    zones TEXT,                          -- JSON {zone: people}
    image TEXT,                          -- annotated image file name, NULL once erased (kept 24 h, ADR 0046)
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 1,
    image_sha TEXT,                      -- SHA-256 of the received file: a photo is counted once, when it changes
    boxes TEXT                           -- JSON [[x0, y0, x1, y1, conf, zone]] in fractions; the image is then clean
);
CREATE INDEX IF NOT EXISTS measures_cam_time ON measures (camera_id, fetched_utc);
CREATE TABLE IF NOT EXISTS live_minutes (   -- live mode (ADR 0049): counts per minute, never a person
    source TEXT NOT NULL,
    minute_utc TEXT NOT NULL,
    forward INTEGER NOT NULL,            -- passages across the line, each direction
    backward INTEGER NOT NULL,
    people_max INTEGER NOT NULL,         -- people in view, most and mean over the minute
    people_mean REAL NOT NULL,
    still_share REAL,                    -- share of the minute the camera stood still, when it tours (ADR 0054)
    present INTEGER,                     -- people across the views of a touring camera, each view once (ADR 0056)
    PRIMARY KEY (source, minute_utc)
);
CREATE TABLE IF NOT EXISTS live_stops (  -- each stop of a touring camera on one of its views (ADR 0056)
    source TEXT NOT NULL,
    view INTEGER NOT NULL,
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    people INTEGER NOT NULL,             -- median of the people seen during the stop
    PRIMARY KEY (source, start_utc)
);
"""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _open(path: Path | str) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    if "image_sha" not in {r[1] for r in con.execute("PRAGMA table_info(measures)")}:   # base made before 0053
        con.execute("ALTER TABLE measures ADD COLUMN image_sha TEXT")
        con.commit()
    if "boxes" not in {r[1] for r in con.execute("PRAGMA table_info(measures)")}:   # base made before the 3D home
        con.execute("ALTER TABLE measures ADD COLUMN boxes TEXT")
        con.commit()
    cols = {r[1] for r in con.execute("PRAGMA table_info(live_minutes)")}
    if "still_share" not in cols:                                                           # base before 0054
        con.execute("ALTER TABLE live_minutes ADD COLUMN still_share REAL")
    if "present" not in cols:                                                               # base before 0056
        con.execute("ALTER TABLE live_minutes ADD COLUMN present INTEGER")
    con.commit()
    return con


class PerThread:
    """One SQLite connection per thread, all to the same file.

    The web server and the scheduler run in several threads. A single shared connection used by two
    threads at once fails ("bad parameter or other API misuse") and a measure is lost without a trace.
    WAL mode lets the connections read side by side; writes wait their turn (timeout 10 s)."""

    def __init__(self, path: Path | str):
        self.path = path
        self._local = threading.local()
        _open(path).close()                      # create the schema now, in the calling thread

    def _con(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = self._local.con = _open(self.path)
        return con

    def __getattr__(self, name: str):
        return getattr(self._con(), name)


def connect(path: Path | str) -> PerThread:
    return PerThread(path)


def add_camera(con: sqlite3.Connection, name: str, url: str, location: str = "", zones_key: str | None = None,
               classes: list[str] | None = None, interval_s: int = 300) -> int:
    cur = con.execute(
        "INSERT INTO cameras (name, url, location, zones_key, classes, interval_s, created_utc) VALUES (?,?,?,?,?,?,?)",
        (name, url, location, zones_key or None, json.dumps(classes or ["personne"]), interval_s, utc_now()))
    con.commit()
    return cur.lastrowid


def cameras(con: sqlite3.Connection, active_only: bool = False) -> list[dict]:
    q = "SELECT * FROM cameras" + (" WHERE active = 1" if active_only else "") + " ORDER BY id"
    return [dict(r) | {"classes": json.loads(r["classes"])} for r in con.execute(q)]


def camera(con: sqlite3.Connection, cam_id: int) -> dict | None:
    r = con.execute("SELECT * FROM cameras WHERE id = ?", (cam_id,)).fetchone()
    return dict(r) | {"classes": json.loads(r["classes"])} if r else None


def set_active(con: sqlite3.Connection, cam_id: int, active: bool) -> None:
    con.execute("UPDATE cameras SET active = ? WHERE id = ?", (int(active), cam_id))
    con.commit()


def add_measure(con: sqlite3.Connection, cam_id: int, status: str, total: int | None = None,
                counts: dict | None = None, zones: dict | None = None, image: str | None = None,
                captured_utc: str | None = None, error: str | None = None, attempts: int = 1,
                fetched_utc: str | None = None, image_sha: str | None = None, boxes: list | None = None) -> int:
    if status == "no_data" and total is not None:
        raise ValueError("a missing image has no count")
    cur = con.execute(
        "INSERT INTO measures (camera_id, fetched_utc, captured_utc, status, total, counts, zones, image, error, attempts,"
        " image_sha, boxes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (cam_id, fetched_utc or utc_now(), captured_utc, status, total,
         json.dumps(counts) if counts is not None else None, json.dumps(zones) if zones is not None else None,
         image, error, attempts, image_sha, json.dumps(boxes) if boxes is not None else None))
    con.commit()
    return cur.lastrowid


def measures(con: sqlite3.Connection, cam_id: int, limit: int = 500) -> list[dict]:
    rows = con.execute("SELECT * FROM measures WHERE camera_id = ? ORDER BY fetched_utc DESC, id DESC LIMIT ?",
                       (cam_id, limit)).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        d["counts"] = json.loads(d["counts"]) if d["counts"] else None
        d["zones"] = json.loads(d["zones"]) if d["zones"] else None
        d["boxes"] = json.loads(d["boxes"]) if d.get("boxes") else None
        out.append(d)
    return out


def last_measure(con: sqlite3.Connection, cam_id: int) -> dict | None:
    m = measures(con, cam_id, limit=1)
    return m[-1] if m else None


def last_image(con: sqlite3.Connection, cam_id: int) -> dict | None:
    r = con.execute("SELECT * FROM measures WHERE camera_id = ? AND image IS NOT NULL ORDER BY fetched_utc DESC, id DESC"
                    " LIMIT 1", (cam_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["boxes"] = json.loads(d["boxes"]) if d.get("boxes") else None
    return d


def images_before(con: sqlite3.Connection, cutoff_utc: str) -> list[dict]:
    """Measures whose image was fetched before cutoff_utc and is still on disk."""
    rows = con.execute("SELECT id, image FROM measures WHERE image IS NOT NULL AND fetched_utc < ?", (cutoff_utc,))
    return [dict(r) for r in rows.fetchall()]


def forget_image(con: sqlite3.Connection, measure_id: int) -> None:
    """The image is erased; the counts of the measure stay."""
    con.execute("UPDATE measures SET image = NULL WHERE id = ?", (measure_id,))
    con.commit()


def add_live_minute(con: sqlite3.Connection, source: str, minute_utc: str, forward: int, backward: int,
                    people_max: int, people_mean: float, still_share: float | None = None,
                    present: int | None = None) -> None:
    con.execute("INSERT OR REPLACE INTO live_minutes (source, minute_utc, forward, backward, people_max, people_mean, "
                "still_share, present) VALUES (?,?,?,?,?,?,?,?)",
                (source, minute_utc, forward, backward, people_max, round(people_mean, 1),
                 None if still_share is None else round(still_share, 2), present))
    con.commit()


def add_live_stop(con: sqlite3.Connection, source: str, view: int, start_utc: str, end_utc: str, people: int) -> None:
    con.execute("INSERT OR REPLACE INTO live_stops VALUES (?,?,?,?,?)", (source, view, start_utc, end_utc, people))
    con.commit()


def live_stops(con: sqlite3.Connection, source: str, since_utc: str) -> list[dict]:
    rows = con.execute("SELECT view, start_utc, end_utc, people FROM live_stops WHERE source = ? AND start_utc >= ? "
                       "ORDER BY start_utc", (source, since_utc)).fetchall()
    return [dict(r) for r in rows]


def live_minutes(con: sqlite3.Connection, source: str, limit: int = 60) -> list[dict]:
    # not the source: a stream address may hold a user name and password
    rows = con.execute("SELECT minute_utc, forward, backward, people_max, people_mean, still_share, present FROM live_minutes "
                       "WHERE source = ? ORDER BY minute_utc DESC LIMIT ?", (source, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]
