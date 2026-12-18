"""The home page: the station as a 3D scale model with its cameras (ADR 0015 for the design, 0055 for the data).

Everything the page shows comes from here: where each camera stands, its state against the usual level of the hour
(above, below, normal, no data), today's measures, the forecast of the whole day and, for the livecams, the people in
view right now.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app import db
from app.live import LIVECAMS
from app.service import (
    LOCAL_TZ,
    NOT_COUNTED,
    day_kind,
    forecast,
    local_time,
    public_holidays,
    school_holidays,
    who_is_off,
)

# The station's 7 webcams, as lesarcs.com/fr/livecams-et-webcams lists them on 17/12/2026 (ADR 0057). Each address is
# the one its official player (app.webcam-hd.com/lesarcs/<camera>) asks for the time of its current image, which it
# then shows at full size (ADR 0051); the service makes the same two requests. Positions: the markers of the page's map
# view, same day (SnowPark's marker sits exactly on Grizzly's: kept as given, its label is raised to stay readable).
# 'zones_key': its counting zones (configs/zones_lesarcs.json); without, the whole image is counted.
# 'lift' is the lift's name in the OpenStreetMap data of the model, highlighted when selected.
VIEWER = "https://app.webcam-hd.com/api/webcam/{}/last-update?config={}"
WEBCAMS = [
    {"name": "Arcabulle", "location": "Arc 1800, télésiège de l'Arcabulle", "zones_key": "arcabulle",
     "url": VIEWER.format("les-arcs_arcabulle/les-arcs_arcabulle", 184),
     "lnglat": [6.810725, 45.551178], "sector": "1800", "lift": "Arcabulle"},
    {"name": "Grizzly", "location": "Peisey-Vallandry, télésiège du Grizzly", "zones_key": "grizzly",
     "url": VIEWER.format("peisey-vallandry_grizzly/peisey-vallandry_grizzly", 185),
     "lnglat": [6.792144, 45.548214], "sector": "peisey", "lift": "Grizzly"},
    {"name": "Varet", "location": "Arc 2000, arrivée du Varet (2 600 m)", "zones_key": None,
     "url": VIEWER.format("les_arcs_catex/les-arcs_catex", 819),
     "lnglat": [6.836849, 45.554963], "sector": "2000", "lift": "Varet"},
    {"name": "Arpette", "location": "Arc 2000, télésiège de l'Arpette", "zones_key": None,
     "url": VIEWER.format("les-arcs_arpette/les-arcs_arpette", 106),
     "lnglat": [6.811082, 45.572518], "sector": "1800", "lift": "Arpette"},
    {"name": "Aiguille Rouge", "location": "Arc 2000, sommet de l'Aiguille Rouge (3 226 m)", "zones_key": None,
     "url": VIEWER.format("les_arcs_aiguille/les-arcs_aiguille", 182),
     "lnglat": [6.847782, 45.551646], "sector": "2000", "lift": "Aiguille Rouge"},
    {"name": "SnowPark", "location": "Les Arcs / Peisey-Vallandry, snowpark", "zones_key": None,
     "url": VIEWER.format("les_arcs_snowpark/les-arcs_snowpark", 180),
     "lnglat": [6.792144, 45.548214], "sector": "peisey", "lift": "Snow Park", "label_lift": 30},
    {"name": "Vanoise Express", "location": "Peisey-Vallandry, gare du Vanoise Express", "zones_key": None,
     "url": VIEWER.format("Peisey-Vallandry_vanoise-expresse/Peisey-Vallandry_vanoise-expresse", 186),
     "lnglat": [6.763596, 45.551125], "sector": "peisey", "lift": None},
]
PLACES = {w["name"]: w for w in WEBCAMS}
# No longer on the station's list (17/12/2026); its image has not changed since 20/11/2026: paused, history kept.
RETIRED = {"Mont-Blanc"}


def sync_webcams(con) -> list[int]:
    """The database follows the station's list: a missing webcam is added, a known one gets its current address,
    a retired one is paused (its measures stay). Returns the ids added."""
    known = {c["name"]: c for c in db.cameras(con)}
    added = []
    for w in WEBCAMS:
        c = known.get(w["name"])
        if c is None:
            added.append(db.add_camera(con, w["name"], w["url"], w["location"], w["zones_key"]))
        elif c["url"] != w["url"] or c["location"] != w["location"]:
            con.execute("UPDATE cameras SET url = ?, location = ? WHERE id = ?", (w["url"], w["location"], c["id"]))
            con.commit()
    for name in RETIRED & set(known):
        db.set_active(con, known[name]["id"], False)
    return added


HOURS_FILE = Path("configs/opening_hours_lesarcs.json")


def hm_minutes(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def opening_hours() -> dict:
    """The key moments of the day (ADR 0058): the station's, and for each camera those of the lift it films, in
    minutes since local midnight."""
    cfg = json.loads(HOURS_FILE.read_text(encoding="utf-8")) if HOURS_FILE.exists() else None
    if not cfg:
        return {"station": None, "cameras": {}}
    st = cfg["station"]
    station = {"first_lift": hm_minutes(st["first_lift"]), "last_lift": hm_minutes(st["last_lift"]),
               "slopes_closed": hm_minutes(st["slopes_closed"]), "source": cfg["source"], "read_on": cfg["read_on"]}
    cams = {}
    for cam, lift in cfg["cameras"].items():
        h = cfg["lifts"][lift]
        cams[cam] = {"lift": lift, "open": hm_minutes(h["open"]), "last": hm_minutes(h["last"])}
    return {"station": station, "cameras": cams}


KIND_WORDS = {"semaine": "Jour de semaine", "repos": "Week-end ou jour férié", "vacances": "Vacances scolaires"}


def minute_of(t: datetime) -> int:
    return t.hour * 60 + t.minute


def camera_card(con, c: dict, today) -> dict:
    """One webcam for the page: state, last count, today's points and the day's forecast."""
    last, shot, place = c["last"], c["shot"], PLACES.get(c["name"], {})
    points = []
    for p in c["series"]:
        t = local_time({"fetched_utc": p["t"], "captured_utc": p["captured"]})
        if t.date() == today:
            points.append({"m": minute_of(t), "total": p["total"], "status": p["status"], "alert": p["alert"],
                           "below": p["below"], "normal": p["normal"],
                           "rejected": (p["error"] or "").startswith("Image mal assemblée")})
    return {
        "kind": "cam", "id": f"cam-{c['id']}", "cam_id": c["id"], "name": c["name"], "where": c["location"],
        "lnglat": place.get("lnglat"), "sector": place.get("sector"), "lift": place.get("lift"),
        "labelLift": place.get("label_lift", 0),
        "state": {"alert": "alert", "below": "below", "no_data": "nd", "empty": "nd"}.get(c["state"], "ok"),
        "uncounted": c["name"] in NOT_COUNTED,                            # image shown, no detection run on it
        "total": last["total"] if last else None, "normal": last["normal"] if last else None,
        "counts": (last["counts"] or {}) if last and last["status"] == "ok" else {},   # per class (a new model's too)
        "low": last["low"] if last else None, "high": last["high"] if last else None, "sd": last["sd"] if last else None,
        "days": last["days"] if last else 0, "t": last["t"] if last else None, "error": last["error"] if last else None,
        "image": shot["image"] if shot else None, "image_t": (shot["captured_utc"] or shot["fetched_utc"]) if shot else None,
        "image_counted": bool(shot and shot["status"] == "ok"), "boxes": shot["boxes"] if shot else None,
        "zones_key": c["zones_key"], "interval_s": c["interval_s"], "active": bool(c["active"]),
        "today": points, "forecast": forecast(con, c["id"], today),
    }


def live_card(con, lv, today) -> dict:
    s, cam = lv.snapshot(), LIVECAMS.get(lv.key, {})
    minutes = []
    for m in db.live_minutes(con, lv.store, 900):
        t = datetime.fromisoformat(m["minute_utc"]).astimezone(LOCAL_TZ)
        if t.date() == today:
            minutes.append({"m": minute_of(t), "max": m["people_max"], "mean": m["people_mean"],
                            "passages": m["forward"] + m["backward"], "still": m["still_share"]})
    return {
        "kind": "live", "id": f"live-{lv.key}", "key": lv.key, "name": lv.name, "where": lv.place, "page": lv.page,
        "lnglat": cam.get("lnglat"), "sector": cam.get("sector"), "lift": cam.get("lift"),
        "labelLift": cam.get("label_lift", 0),
        "state": "nd" if s["error"] or not s["running"] else "live", "total": s["people"], "moving": s["moving"],
        "passages": s["forward"] + s["backward"], "error": s["error"], "tour": lv.tour, "minutes": minutes,
        "present": s.get("present"), "view": s.get("view"), "views": s.get("views", []), "groups": s.get("groups", []),
        "counts": s.get("classes", {}),                                   # the other classes in the image now
    }


def station(con, cams: list[dict], lives: list, now: datetime | None = None) -> dict:
    now = now or datetime.now(LOCAL_TZ)
    today = now.date()
    off = school_holidays(today)
    return {
        "now": now.isoformat(timespec="seconds"), "minute": minute_of(now),
        "day": {"kind": day_kind(today), "label": KIND_WORDS[day_kind(today)], "holiday": public_holidays(today.year).get(today),
                "off": who_is_off(off)},
        "sites": [camera_card(con, c, today) for c in cams if c["name"] not in RETIRED] + [live_card(con, lv, today) for lv in lives if lv.configured],
        "hours": opening_hours(),
    }


def zones_for_page(cam: dict) -> list[dict]:
    """The counting zones of a camera in fractions of its image, one entry per zone with all its parts."""
    w, h = cam["image_size"]
    out: dict[str, dict] = {}
    for z in cam["zones"]:
        e = out.setdefault(z["id"], {"id": z["id"], "name": z["name"], "status": z.get("status", "comptée"), "parts": []})
        e["parts"].append([[round(x / w, 4), round(y / h, 4)] for x, y in z["polygon"]])
    return list(out.values())
