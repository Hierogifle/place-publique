"""Calibrate the view book of a touring livecam on a recording, then write the named views for the service (ADR 0056).

A recording is one still picture per stop of the camera, named <prefix>_<k>.jpg in stop order, kept out of Git (they
are webcam images). The labels say by eye which stops show the same view: one letter per stop, in the same order.

    python scripts/view_calibration.py REC_DIR vagere ABCBADCBAEFCBAEEEDAGB \
        --names "A=Résidences du front de neige:Village" ... --out data/app/station/views/vagere.npz

It prints the likeness of stops on the same view and on other views, the threshold halfway between, and the errors
of the book run in stop order (pairs of stops wrongly put together or apart) for a range of thresholds. A stop that
does not look like the looks its view already has (another light) is kept as one more look of that view.

When the service has opened a new view that a person recognises as a known one under another light (the lights of
the square go off at midnight), join them in the book the service keeps (stop the service first, it rewrites it):

    python scripts/view_calibration.py --book data/app/station/views/vagere.npz --merge 9=3"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flowview.track import ViewBook


def errors(ids: list[int], labels: str) -> int:
    n = len(ids)
    return sum((ids[i] == ids[j]) != (labels[i] == labels[j]) for i in range(n) for j in range(i + 1, n))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("rec", type=Path, nargs="?")
    ap.add_argument("prefix", nargs="?")
    ap.add_argument("labels", nargs="?")
    ap.add_argument("--names", nargs="*", default=[], help="LETTER=name:group")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--book", type=Path, help="a book the service keeps, for --merge")
    ap.add_argument("--merge", nargs="*", default=[], help="NEW=KNOWN: view NEW is another look of view KNOWN")
    a = ap.parse_args()
    if a.book:
        book = ViewBook()
        book.load(a.book)
        for m in a.merge:
            new, known = (int(x) for x in m.split("="))
            book.merge(new, known)
            print(f"view {new} is now a look of view {known}")
        book.save(a.book)
        print({v["id"]: (v["name"], len(v["looks"])) for v in book.views})
        return
    pics = sorted(a.rec.glob(f"{a.prefix}_stop_*.jpg"), key=lambda p: int(p.stem.rsplit("_", 1)[1]))
    if len(pics) != len(a.labels):
        sys.exit(f"{len(pics)} stops but {len(a.labels)} labels")
    frames = [cv2.imread(str(p)) for p in pics]
    book = ViewBook()
    th = [book.thumb(f) for f in frames]
    pairs = [(a.labels[i] == a.labels[j], book.similarity(th[i], th[j]))
             for i in range(len(th)) for j in range(len(th)) if i != j]
    same = [s for k, s in pairs if k]
    other = [s for k, s in pairs if not k]
    cut = (min(same) + max(other)) / 2
    print(f"{len(pics)} stops, {len(set(a.labels))} views by eye")
    print(f"same view: lowest {min(same):.3f}  |  other views: highest {max(other):.3f}  |  "
          f"gap {min(same) - max(other):+.3f}  |  threshold {cut:.2f}")
    for thr in [*np.arange(0.1, 0.91, 0.05).round(2), round(cut, 2)]:
        b = ViewBook(min_corr=thr)
        ids = [b.match(f)["id"] for f in frames]
        print(f"  min_corr {thr:.2f}: {len(b.views)} views, {errors(ids, a.labels)} wrong pairs")
    if a.out:
        b = ViewBook(min_corr=round(cut, 2))
        first: dict[str, dict] = {}
        for f, lab in zip(frames, a.labels, strict=True):
            if lab not in first:
                first[lab] = b.match(f)
            elif b.likeness(first[lab], b.thumb(f))[0] < b.min_corr:
                first[lab]["looks"].append(b.thumb(f))      # the same view under another light
        names = dict(n.split("=", 1) for n in a.names)
        for lab, v in first.items():
            name, _, group = names.get(lab, "").partition(":")
            v["name"], v["group"] = name or None, group or None
        a.out.parent.mkdir(parents=True, exist_ok=True)
        b.save(a.out)
        print(f"wrote {len(b.views)} views, {sum(len(v['looks']) for v in b.views)} looks, to {a.out}")


if __name__ == "__main__":
    main()
