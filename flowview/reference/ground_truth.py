"""Build data/reference/ground_truth.csv: people counted per image and per v3 zone (ADR 0034).

Sources (kept out of Git):
- Session A: CVAT job 4 export after correction (ADR 0033). Points sit mid-body; the zone is decided at the
  feet (ADR 0032), so each point takes the feet of the nearest pre-annotation box, or its own position if
  it was added by hand.
- Session B: B_reference_corrige.json, corrected by the agent (ADR 0036); feet are stored per point.

Session B is counted on the zone parts that were visible while annotating (ADR 0039).
One row per image and zone, with `hors` for points outside every v3 zone. `personne` counts every person,
`incertain` how many of them carry the incertain flag.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from flowview.zones import annotated_camera, load_zones, zone_of

SESS = Path("data/reference/sessions")
CAMERA = {"ARC": "arcabulle", "GRZ": "grizzly", "MTB": "mont-blanc"}


def _feet_from_preannotation(x: float, y: float, pre: list[dict]) -> tuple[float, float]:
    best, dist = None, None
    for p in pre:
        h = p["box"][3] - p["box"][1]
        d = ((p["x"] - x) ** 2 + (p["y"] - y) ** 2) ** 0.5
        if d <= max(8.0, 0.7 * h) and (dist is None or d < dist):
            best, dist = p, d
    return (best["foot_x"], best["foot_y"]) if best else (x, y)


def session_a() -> dict[str, list[dict]]:
    files = sorted(p.name for p in (SESS / "A_pistes").glob("*.jpg"))
    pre = json.loads((SESS / "A_pistes_preannotation_v2.json").read_text(encoding="utf-8"))["images"]
    job = json.loads((SESS / "A_pistes_job4_apres_correction.json").read_text(encoding="utf-8"))
    out: dict[str, list[dict]] = {f: [] for f in files}
    for s in job["shapes"]:
        f = files[s["frame"]]
        label = {1: "personne", 8: "animal"}.get(s["label_id"], str(s["label_id"]))
        x, y = s["points"][:2]
        fx, fy = _feet_from_preannotation(x, y, pre.get(f, [])) if label == "personne" else (x, y)
        unsure = any(a["spec_id"] == 1 and a["value"] == "true" for a in s["attributes"])
        out[f].append({"label": label, "foot_x": fx, "foot_y": fy, "incertain": unsure})
    return out


def session_b() -> dict[str, list[dict]]:
    return json.loads((SESS / "B_reference_corrige.json").read_text(encoding="utf-8"))["images"]


def build(out_path: Path = Path("data/reference/ground_truth.csv")) -> int:
    cams = load_zones(Path("configs/zones_lesarcs.json"))
    with open("data/reference/manifest.csv", encoding="utf-8") as fh:
        meta = {r["file"]: r for r in csv.DictReader(fh)}
    rows = []
    for session, images in (("A", session_a()), ("B", session_b())):
        for f, pts in sorted(images.items()):
            cam = cams[CAMERA[f[:3]]]
            if session == "B":
                cam = annotated_camera(cam)     # only the parts that were visible while annotating
            m = meta[f]
            size = (int(m["width"]), int(m["height"]))
            n, unsure = Counter(), Counter()
            for p in pts:
                if p["label"] != "personne":
                    continue
                z = zone_of((p["foot_x"], p["foot_y"]), cam, size) or "hors"
                n[z] += 1
                unsure[z] += bool(p["incertain"])
            for z in list(dict.fromkeys(zz["id"] for zz in cam["zones"])) + ["hors"]:
                rows.append({"file": f, "slot_id": m["slot_id"], "camera": m["camera"], "crowd_level": m["crowd_level"],
                             "moment": m["moment"], "session": session, "zone": z,
                             "personne": n[z], "incertain": unsure[z]})
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len({r["file"] for r in rows})


if __name__ == "__main__":
    print(build(*[Path(a) for a in sys.argv[1:]]), "images")
