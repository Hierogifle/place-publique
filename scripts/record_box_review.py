"""Record the verdicts given by eye on the review sheets of flowview.boxes (18/12/2026, by the agent).

The sheets (data/reference/boxes/planches/, out of Git) number each case; cases.json lists them in the same order.
Verdicts are stored by image and box coordinates, not by number, so that a rebuild cannot shift them.
- rectangle_sans_point (every confident YOLO26x box, score >= 0.6, in an annotated zone, that no point explains):
  P = a real person the ground truth misses, F = not a person, ? = cannot tell; unlisted numbers are P.
- rectangle_sans_point_bas: random sample of 96 among the 727 boxes scored 0.4 to 0.6, same verdicts.
- point_sans_rectangle: estimated boxes (session A points no detection contains); ? = box doubtful.
"""
import json
from collections import Counter
from pathlib import Path

OUT = Path("data/reference/boxes")
cases = json.loads((OUT / "cases.json").read_text(encoding="utf-8"))

# rectangle_sans_point, sheets 01 to 17 (773 cases)
HIGH_F = {385, 395, 444, 535, 551, 562, 572, 591, 632, 637, 691, 701, 703, 710, 726, 732, 743}
# 385/395/551/572/637/701/710/726/743: the same dark block at the edge of a slope, image after image
HIGH_Q = {229, 263, 311, 312, 327, 436, 453, 456, 481, 511, 527, 541, 548, 594, 606, 607, 629, 642, 659, 670, 689,
          725, 772}
LOW_F = {33, 57, 58, 59, 64, 66, 79, 86, 89}
LOW_Q = {29, 31, 34, 47, 68, 71, 72, 73, 82, 92, 94}
EST_Q = {26, 27, 97, 123}


def verdicts(items, f_set, q_set):
    out = []
    for n, c in enumerate(items):
        v = "F" if n in f_set else "?" if n in q_set else "P"
        out.append({"file": c["file"], "box": c["box"], "conf": c.get("conf"), "zone": c.get("zone"), "verdict": v})
    return out


review = {
    "note": "Verdicts by eye on the review sheets, 18/12/2026 (agent). P real person without a point, F not a person, "
            "? cannot tell. Nothing is added to the ground truth: that is Romuald's decision.",
    "rectangle_sans_point": verdicts(cases["rectangle_sans_point"], HIGH_F, HIGH_Q),
    "rectangle_sans_point_bas": verdicts(cases["rectangle_sans_point_bas"], LOW_F, LOW_Q),
    "rectangle_sans_point_bas_total": cases["rectangle_sans_point_bas_total"][0]["n"],
    "point_sans_rectangle": [{"file": c["file"], "id": c["id"], "verdict": "?" if n in EST_Q else "ok"}
                             for n, c in enumerate(cases["point_sans_rectangle"])],
    "box_fix": {},
}
hi = Counter(v["verdict"] for v in review["rectangle_sans_point"])
lo = Counter(v["verdict"] for v in review["rectangle_sans_point_bas"])
est = Counter(v["verdict"] for v in review["point_sans_rectangle"])
n_low = review["rectangle_sans_point_bas_total"]
review["summary"] = {
    "rectangle sans point, score ≥ 0,6 (tous vus)": {"cas": sum(hi.values()), "vraies personnes": hi["P"],
                                                     "pas une personne": hi["F"], "douteux": hi["?"]},
    "rectangle sans point, score 0,4 à 0,6 (échantillon)": {"cas": n_low, "vus": sum(lo.values()),
                                                           "vraies personnes": lo["P"], "pas une personne": lo["F"],
                                                           "douteux": lo["?"]},
    "point sans rectangle (rectangle estimé)": {"cas": sum(est.values()), "vus": sum(est.values()),
                                                "rectangle juste": est["ok"], "douteux": est["?"]},
}
(OUT / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(review["summary"], ensure_ascii=False, indent=1))
