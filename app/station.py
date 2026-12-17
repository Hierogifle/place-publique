"""The home page: the station as a 3D scale model with its cameras (ADR 0015 for the design, 0055 for the data).

Everything the page shows comes from here: where each camera stands, its state against the usual level of the hour
(above, below, normal, no data), today's measures, the forecast of the whole day and, for the livecams, the people in
view right now.
"""
from __future__ import annotations

from datetime import datetime

from app import db
from app.live import LIVECAMS
from app.service import LOCAL_TZ, day_kind, forecast, local_time, public_holidays, school_holidays, who_is_off

# Where the webcams stand (docs/sources.md § 1.1, from the markers of the station's map view, checked 17/11/2026),
# by zones key. 'lift' is the lift's name in the OpenStreetMap data of the model, highlighted when selected.
PLACES = {
    "arcabulle": {"lnglat": [6.810725, 45.551178], "sector": "1800", "lift": "Arcabulle"},
    "grizzly": {"lnglat": [6.792144, 45.548214], "sector": "peisey", "lift": "Grizzly"},
    "mont-blanc": {"lnglat": [6.810735, 45.586964], "sector": "1600", "lift": "Mont-Blanc"},
}
KIND_WORDS = {"semaine": "Jour de semaine", "repos": "Week-end ou jour férié", "vacances": "Vacances scolaires"}


def minute_of(t: datetime) -> int:
    return t.hour * 60 + t.minute


def camera_card(con, c: dict, today) -> dict:
    """One webcam for the page: state, last count, today's points and the day's forecast."""
    last, shot, place = c["last"], c["shot"], PLACES.get(c["zones_key"] or "", {})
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
        "state": {"alert": "alert", "below": "below", "no_data": "nd", "empty": "nd"}.get(c["state"], "ok"),
        "total": last["total"] if last else None, "normal": last["normal"] if last else None,
        "low": last["low"] if last else None, "high": last["high"] if last else None,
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
        "state": "nd" if s["error"] or not s["running"] else "live", "total": s["people"], "moving": s["moving"],
        "passages": s["forward"] + s["backward"], "error": s["error"], "tour": lv.tour, "minutes": minutes,
        "present": s.get("present"), "view": s.get("view"), "views": s.get("views", []), "groups": s.get("groups", []),
    }


def station(con, cams: list[dict], lives: list, now: datetime | None = None) -> dict:
    now = now or datetime.now(LOCAL_TZ)
    today = now.date()
    off = school_holidays(today)
    return {
        "now": now.isoformat(timespec="seconds"), "minute": minute_of(now),
        "day": {"kind": day_kind(today), "label": KIND_WORDS[day_kind(today)], "holiday": public_holidays(today.year).get(today),
                "off": who_is_off(off)},
        "sites": [camera_card(con, c, today) for c in cams] + [live_card(con, lv, today) for lv in lives if lv.configured],
    }


def zones_for_page(cam: dict) -> list[dict]:
    """The counting zones of a camera in fractions of its image, one entry per zone with all its parts."""
    w, h = cam["image_size"]
    out: dict[str, dict] = {}
    for z in cam["zones"]:
        e = out.setdefault(z["id"], {"id": z["id"], "name": z["name"], "status": z.get("status", "comptée"), "parts": []})
        e["parts"].append([[round(x / w, 4), round(y / h, 4)] for x, y in z["polygon"]])
    return list(out.values())
