"""Follow people across the frames of a video and count who crosses a line (live mode, ADR 0049).

A tracker in the spirit of ByteTrack (Zhang et al., ECCV 2022), written here with scipy so that every step can be
explained and no extra package is needed:
1. each track predicts where its box will be (constant velocity);
2. confident detections are matched to the predictions by overlap (IoU), with the Hungarian algorithm;
3. tracks left over get a second chance with the low-confidence detections: a person half hidden behind another
   keeps their track instead of starting a new one;
4. what is still unmatched is paired by the distance between box centres, up to `max_dist` box heights: far-away
   skiers are 10 to 20 px wide, so a step of a few pixels before the track knows its speed already ruins the overlap
   (measured: without this step, a pan over Grizzly gave 107 numbers for about 30 people);
5. a confident detection that matches nothing starts a track; a track unseen for `max_lost` frames ends.

Privacy (conformite.md): a track is a number valid only while the person is in view. Nothing about it is stored or
shown beyond the frame; only counts leave this module (passages per minute, people in view). No face, no attribute,
no re-identification between cameras or between visits.

    python -m flowview.track VIDEO --line 0.1,0.6,0.9,0.6 [--every 2] [--out annotated.mp4] [--max-frames N]
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

Box = tuple[float, float, float, float]


def iou_matrix(a: list[Box], b: list[Box]) -> np.ndarray:
    """Intersection over union of every box of a with every box of b."""
    if not a or not b:
        return np.zeros((len(a), len(b)))
    A, B = np.asarray(a, float)[:, None, :], np.asarray(b, float)[None, :, :]
    iw = np.clip(np.minimum(A[..., 2], B[..., 2]) - np.maximum(A[..., 0], B[..., 0]), 0, None)
    ih = np.clip(np.minimum(A[..., 3], B[..., 3]) - np.maximum(A[..., 1], B[..., 1]), 0, None)
    inter = iw * ih
    area = lambda X: (X[..., 2] - X[..., 0]) * (X[..., 3] - X[..., 1])
    return inter / np.maximum(area(A) + area(B) - inter, 1e-9)


def match_by_distance(tracks: list[Box], dets: list[Box], max_dist: float | list[float]
                      ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Hungarian matching on the distance between centres, in box heights; pairs farther than max_dist (one value, or
    one per track) are refused."""
    pairs = []
    if tracks and dets:
        T, D = np.asarray(tracks, float), np.asarray(dets, float)
        tc = np.stack([(T[:, 0] + T[:, 2]) / 2, (T[:, 1] + T[:, 3]) / 2], 1)
        dc = np.stack([(D[:, 0] + D[:, 2]) / 2, (D[:, 1] + D[:, 3]) / 2], 1)
        h = np.maximum((T[:, 3] - T[:, 1])[:, None], 1.0)
        dist = np.linalg.norm(tc[:, None, :] - dc[None, :, :], axis=2) / h
        rows, cols = linear_sum_assignment(dist)
        gate = np.broadcast_to(np.asarray(max_dist, float), (len(tracks),))
        pairs = [(r, c) for r, c in zip(rows, cols, strict=True) if dist[r, c] <= gate[r]]
    used_t, used_d = {r for r, _ in pairs}, {c for _, c in pairs}
    return pairs, [i for i in range(len(tracks)) if i not in used_t], [j for j in range(len(dets)) if j not in used_d]


def match(tracks: list[Box], dets: list[Box], min_iou: float) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Hungarian matching on 1 - IoU; pairs below min_iou are refused. Returns pairs, unmatched tracks, unmatched dets."""
    m = iou_matrix(tracks, dets)
    pairs = []
    if m.size:
        rows, cols = linear_sum_assignment(-m)
        pairs = [(r, c) for r, c in zip(rows, cols, strict=True) if m[r, c] >= min_iou]
    used_t, used_d = {r for r, _ in pairs}, {c for _, c in pairs}
    return pairs, [i for i in range(len(tracks)) if i not in used_t], [j for j in range(len(dets)) if j not in used_d]


@dataclass
class Track:
    id: int
    box: Box
    conf: float
    seen_at: int = 0                                                # video frame of the last update
    velocity: tuple[float, float] = (0.0, 0.0)                      # pixels per video frame
    hits: int = 1
    trail: list[tuple[float, float]] = field(default_factory=list)

    def predicted(self, frame: int) -> Box:
        dx, dy = self.velocity
        x0, y0, x1, y1 = self.box
        k = frame - self.seen_at
        return (x0 + k * dx, y0 + k * dy, x1 + k * dx, y1 + k * dy)

    @property
    def foot(self) -> tuple[float, float]:
        x0, _, x1, y1 = self.box
        return ((x0 + x1) / 2, y1)

    def update(self, box: Box, conf: float, frame: int) -> None:
        steps = max(frame - self.seen_at, 1)
        (ox, oy), (nx, ny) = self.center(self.box), self.center(box)
        vx, vy = (nx - ox) / steps, (ny - oy) / steps
        a = 0.6 if self.hits > 1 else 1.0                            # smoothing of the velocity, once it is known
        self.velocity = (a * vx + (1 - a) * self.velocity[0], a * vy + (1 - a) * self.velocity[1])
        self.box, self.conf, self.seen_at = box, conf, frame
        self.hits += 1
        self.trail = (self.trail + [self.foot])[-30:]

    @staticmethod
    def center(b: Box) -> tuple[float, float]:
        return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


class Tracker:
    def __init__(self, high: float = 0.4, low: float = 0.15, min_iou: float = 0.2, max_dist: float = 0.6,
                 max_lost: int = 15, min_hits: int = 2):
        self.high, self.low, self.min_iou, self.max_dist = high, low, min_iou, max_dist
        self.max_lost, self.min_hits = max_lost, min_hits
        self.tracks: list[Track] = []
        self._next = 1
        self.frame = 0

    def step(self, detections: list[tuple[float, Box]], gap: int = 1) -> list[Track]:
        """Feed one frame's detections (confidence, box), `gap` video frames after the previous one (more than 1 when
        frames were skipped); returns the confirmed tracks seen in this frame. max_lost counts video frames."""
        self.frame += gap
        f = self.frame
        strong = [(c, b) for c, b in detections if c >= self.high]
        weak = [(c, b) for c, b in detections if self.low <= c < self.high]
        pred = [t.predicted(f) for t in self.tracks]
        pairs, left, new = match(pred, [b for _, b in strong], self.min_iou)
        for ti, di in pairs:
            self.tracks[ti].update(strong[di][1], strong[di][0], f)
        pairs2, still, _ = match([pred[i] for i in left], [b for _, b in weak], self.min_iou)
        for k, di in pairs2:
            self.tracks[left[k]].update(weak[di][1], weak[di][0], f)
        rest = [left[k] for k in still]
        # the gate widens with the frames elapsed: a person may have walked further
        gates = [self.max_dist * (f - self.tracks[i].seen_at) for i in rest]
        pairs3, _, new_k = match_by_distance([pred[i] for i in rest], [strong[j][1] for j in new], gates)
        for k, dj in pairs3:
            c, b = strong[new[dj]]
            self.tracks[rest[k]].update(b, c, f)
        for dj in new_k:
            c, b = strong[new[dj]]
            t = Track(self._next, b, c, seen_at=f)
            t.trail = [t.foot]
            self.tracks.append(t)
            self._next += 1
        self.tracks = [t for t in self.tracks if f - t.seen_at <= self.max_lost]
        return [t for t in self.tracks if t.seen_at == f and t.hits >= self.min_hits]


def side(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Sign of the cross product: which side of the line a-b the point p is on."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


class LineCounter:
    """Counts tracks whose feet cross the segment a-b, once per track, in each direction.

    Looking from a towards b, 'forward' is a crossing from right to left, 'backward' from left to right: with a line
    drawn from top to bottom, people walking left count forward."""

    def __init__(self, a: tuple[float, float], b: tuple[float, float]):
        self.a, self.b = a, b
        self.last: dict[int, float] = {}
        self.done: set[int] = set()
        self.forward = self.backward = 0

    def update(self, tracks: list[Track]) -> int:
        crossed = 0
        for t in tracks:
            s = side(t.foot, self.a, self.b)
            if s == 0:                       # feet exactly on the line: wait for the side they leave it by
                continue
            prev = self.last.get(t.id)
            self.last[t.id] = s
            if prev is None or t.id in self.done or prev * s >= 0 or not self._within(t.foot):
                continue
            self.done.add(t.id)
            crossed += 1
            if s > 0:
                self.forward += 1
            else:
                self.backward += 1
        return crossed

    def directions(self) -> tuple[str, str]:
        """In words, where 'forward' and 'backward' people go on the image: ('vers la gauche', 'vers la droite')..."""
        (ax, ay), (bx, by) = self.a, self.b
        nx, ny = -(by - ay), bx - ax                                  # a normal to the line
        if side((ax + nx, ay + ny), self.a, self.b) < 0:
            nx, ny = -nx, -ny                                         # now (nx, ny) points to the forward side
        if abs(nx) >= abs(ny):
            return ("vers la droite", "vers la gauche") if nx > 0 else ("vers la gauche", "vers la droite")
        return ("vers le bas", "vers le haut") if ny > 0 else ("vers le haut", "vers le bas")

    def _within(self, p: tuple[float, float]) -> bool:
        """The crossing point must fall on the segment, not on its extension."""
        (ax, ay), (bx, by) = self.a, self.b
        dx, dy = bx - ax, by - ay
        u = ((p[0] - ax) * dx + (p[1] - ay) * dy) / max(dx * dx + dy * dy, 1e-9)
        return -0.05 <= u <= 1.05

    def forget(self, alive: set[int]) -> None:
        """Drop the memory of tracks that ended: nothing about a person outlives their presence in view."""
        self.last = {k: v for k, v in self.last.items() if k in alive}
        self.done &= alive


class CameraMotion:
    """Tells whether the camera itself moves, from the shift between consecutive frames (phase correlation).

    The station's livecams tour their views: measured on 16/12/2026 over 2 min each, Vagère is still 30 % of the time
    and Arc 2000 38 %, in phases of 6 to 12 s. While the camera turns, everything slides across the counting line, so
    no passage may be counted (ADR 0054). Still means a median shift, over the last 3 frames, under `max_shift` of the
    width (0.4 px on a 160 px copy: the still phases measured 0.0 to 0.3, the moves 1 px and more); counting resumes
    after `settle` still frames."""

    WIDTH = 160

    def __init__(self, max_shift: float = 0.0025, settle: int = 5):
        self.max_shift, self.settle = max_shift, settle
        self.prev: np.ndarray | None = None
        self.shifts: list[float] = []
        self.still_for = 0

    def update(self, frame: np.ndarray) -> bool:
        """True while the camera moves or has just stopped."""
        import cv2
        h = max(1, round(frame.shape[0] * self.WIDTH / frame.shape[1]))
        g = cv2.resize(frame, (self.WIDTH, h), interpolation=cv2.INTER_AREA)
        g = (cv2.cvtColor(g, cv2.COLOR_BGR2GRAY) if g.ndim == 3 else g)[h // 15:].astype(np.float32)  # not the clock
        prev, self.prev = self.prev, g
        if prev is None or prev.shape != g.shape:
            self.still_for = 0
            return True
        if g.std() < 1 or prev.std() < 1:                 # a blank picture has nothing to measure a shift on
            shift = 0.0
        else:
            (dx, dy), _ = cv2.phaseCorrelate(prev, g)
            shift = float(np.hypot(dx, dy))
        self.shifts = (self.shifts + [shift])[-3:]
        still = float(np.median(self.shifts)) < self.max_shift * self.WIDTH
        self.still_for = self.still_for + 1 if still else 0
        return self.still_for < self.settle


def draw(frame: np.ndarray, tracks: list[Track], counter: LineCounter, people: int, label: bool = True,
         paused: bool = False) -> np.ndarray:
    import cv2
    out = frame.copy()
    color = (150, 150, 150) if paused else (80, 200, 255)                    # grey: passages paused
    cv2.line(out, tuple(map(int, counter.a)), tuple(map(int, counter.b)), color, 1 if paused else 2)
    for t in tracks:
        x0, y0, x1, y1 = map(int, t.box)
        cv2.rectangle(out, (x0, y0), (x1, y1), (230, 230, 230), 1)
        if len(t.trail) > 1:
            cv2.polylines(out, [np.asarray(t.trail, np.int32)], False, (120, 180, 255), 1)
    if not label:
        return out
    txt = f"dans l'image : {people}   passages : {counter.forward} / {counter.backward}"
    cv2.putText(out, txt, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
    cv2.putText(out, txt, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
    return out


def run(video: str, line: tuple[float, float, float, float], detector=None, every: int = 1,
        max_frames: int | None = None, out: str | None = None) -> dict:
    """Track people in a video file or stream; returns per-minute aggregates (video time) and totals."""
    import cv2
    from PIL import Image
    if detector is None:
        from app.inference import Detector
        detector = Detector()
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    a, b = (line[0] * w, line[1] * h), (line[2] * w, line[3] * h)
    tracker, counter = Tracker(max_lost=max(8, int(fps))), LineCounter(a, b)
    writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), fps / every, (w, h)) if out else None
    minutes: dict[int, dict] = {}
    n = analysed = 0
    t0 = time.perf_counter()
    while True:
        ok, frame = cap.read()
        if not ok or (max_frames and n >= max_frames):
            break
        n += 1
        if (n - 1) % every:
            continue
        analysed += 1
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        dets = [(c, tuple(bx)) for label, c, bx in detector.detect(img) if label == "personne"]
        tracks = tracker.step(dets, gap=every)
        crossed = counter.update(tracks)
        counter.forget({t.id for t in tracker.tracks})
        m = minutes.setdefault(int((n - 1) / fps // 60), {"passages": 0, "people_max": 0, "people_sum": 0, "frames": 0})
        m["passages"] += crossed
        m["people_max"] = max(m["people_max"], len(tracks))
        m["people_sum"] += len(tracks)
        m["frames"] += 1
        if writer:
            writer.write(draw(frame, tracks, counter, len(tracks)))
    cap.release()
    if writer:
        writer.release()
    secs = time.perf_counter() - t0
    return {"video": str(video), "fps": fps, "frames": n, "analysed": analysed, "seconds": round(secs, 1),
            "analysed_per_s": round(analysed / secs, 2) if secs else None,
            "passages": {"forward": counter.forward, "backward": counter.backward},
            "per_minute": [{"minute": k, "passages": v["passages"], "people_max": v["people_max"],
                            "people_mean": round(v["people_sum"] / v["frames"], 1)} for k, v in sorted(minutes.items())]}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("video", help="video file, or stream address OpenCV can read (RTSP, HLS)")
    ap.add_argument("--line", default="0.05,0.6,0.95,0.6", help="x0,y0,x1,y1 as fractions of width and height")
    ap.add_argument("--every", type=int, default=1, help="analyse one frame out of N")
    ap.add_argument("--max-frames", type=int)
    ap.add_argument("--out", help="annotated video to write (mp4), for checking by eye; never commit it")
    a = ap.parse_args(argv)
    line = tuple(float(v) for v in a.line.split(","))
    print(json.dumps(run(a.video, line, every=a.every, max_frames=a.max_frames, out=a.out), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
