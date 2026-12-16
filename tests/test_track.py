"""Live mode: the tracker keeps one number per person, survives short occlusions, and counts each crossing once."""
from flowview.track import LineCounter, Tracker, iou_matrix, match


def walk(x0, y, step, n, w=20, h=50):
    return [(x0 + i * step, y, x0 + i * step + w, y + h) for i in range(n)]


def test_iou_and_matching():
    m = iou_matrix([(0, 0, 10, 10)], [(0, 0, 10, 10), (5, 0, 15, 10), (50, 50, 60, 60)])
    assert m[0, 0] == 1 and abs(m[0, 1] - 1 / 3) < 1e-9 and m[0, 2] == 0
    pairs, lt, ld = match([(0, 0, 10, 10), (100, 0, 110, 10)], [(101, 0, 111, 10), (1, 0, 11, 10)], 0.3)
    assert sorted(pairs) == [(0, 1), (1, 0)] and lt == [] and ld == []


def test_two_people_keep_their_number_and_cross_once():
    a, b = walk(0, 100, 8, 40), walk(400, 300, -8, 40)          # one walks right, the other left
    tr, line = Tracker(min_hits=1), LineCounter((200, 0), (200, 600))
    ids_a, ids_b = set(), set()
    for i in range(40):
        tracks = tr.step([(0.9, a[i]), (0.8, b[i])])
        line.update(tracks)
        for t in tracks:
            (ids_a if t.box == a[i] else ids_b).add(t.id)
    assert len(ids_a) == 1 and len(ids_b) == 1 and ids_a != ids_b
    assert line.forward + line.backward == 2 and line.forward == 1


def test_skipped_frames_keep_the_track_of_small_fast_people():
    # 10 px wide skiers moving 8 px per video frame, analysed one frame out of 3 (the detector is slower than the video)
    tr, ids = Tracker(min_hits=1), set()
    for i in range(0, 60, 3):
        x = 8 * i
        for t in tr.step([(0.9, (x, 100, x + 10, 125))], gap=3 if i else 1):
            ids.add(t.id)
    assert ids == {1}


def test_directions_in_words():
    assert LineCounter((200, 0), (200, 600)).directions() == ("vers la gauche", "vers la droite")
    assert LineCounter((200, 600), (200, 0)).directions() == ("vers la droite", "vers la gauche")
    assert LineCounter((0, 300), (800, 300)).directions() == ("vers le bas", "vers le haut")
    tr, line = Tracker(min_hits=1), LineCounter((200, 0), (200, 600))
    for box in walk(300, 100, -10, 30):                     # walks left
        line.update(tr.step([(0.9, box)]))
    assert line.forward == 1                                # forward is 'vers la gauche' for this line


def test_a_short_occlusion_keeps_the_track():
    path = walk(0, 100, 6, 30)
    tr = Tracker(min_hits=1, max_lost=5)
    ids = set()
    for i, box in enumerate(path):
        dets = [] if 10 <= i < 14 else [(0.3 if i == 14 else 0.9, box)]   # hidden 4 frames, seen weakly after
        for t in tr.step(dets):
            ids.add(t.id)
    assert ids == {1}


def test_weak_detections_alone_do_not_start_a_track_and_tracks_end():
    tr = Tracker(min_hits=1, max_lost=2)
    assert tr.step([(0.2, (0, 0, 10, 10))]) == []
    tr.step([(0.9, (0, 0, 10, 10))])
    for _ in range(3):
        tr.step([])
    assert tr.tracks == []


def test_feet_landing_exactly_on_the_line_still_count():
    tr, line = Tracker(min_hits=1), LineCounter((100, 0), (100, 600))
    for x in (70, 80, 90, 94, 104, 114):                # foot = x + 6: 76, 86, 96, 100 (on the line), 110, 120
        line.update(tr.step([(0.9, (x, 100, x + 12, 150))]))
    assert line.forward + line.backward == 1


def test_a_crossing_outside_the_segment_does_not_count():
    tr, line = Tracker(min_hits=1), LineCounter((200, 0), (200, 100))   # short segment, top of the frame
    for box in walk(0, 300, 10, 40):                                    # walks under it
        line.update(tr.step([(0.9, box)]))
    assert line.forward + line.backward == 0


def test_live_page_counts_a_video_and_keeps_only_minutes(tmp_path):
    import time

    import cv2
    import numpy as np

    from app import create_app, db
    from app.live import Live

    video = str(tmp_path / "v.mp4")
    vw = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"mp4v"), 20, (320, 120))
    for _ in range(40):
        vw.write(np.full((120, 320, 3), 200, np.uint8))
    vw.release()

    class Walker:                    # one person walking right, 8 px per analysed frame
        def __init__(self):
            self.i = 0

        def detect(self, img, camera=None):
            x = 10 + 8 * (self.i % 40)
            self.i += 1
            return [("personne", 0.9, [x, 40, x + 12, 80])]

    con = db.connect(tmp_path / "t.sqlite")
    live = Live(con, Walker(), source=video, line="0.5,0,0.5,1", loop=False)
    app = create_app({"DB": tmp_path / "t.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": Walker(), "SCHEDULER": False,
                      "LIVE": live})
    c = app.test_client()
    assert "En direct" in c.get("/live").get_data(as_text=True)
    for _ in range(100):
        if not live.snapshot()["running"] and live.snapshot()["started_utc"]:
            break
        time.sleep(0.05)
    r = c.get("/api/live").get_json()
    assert r["configured"] and r["forward"] + r["backward"] == 1 and not r["error"]
    assert r["backward"] == 1          # walking right across a line drawn top to bottom
    rows = db.live_minutes(con, video)
    assert rows and sum(m["forward"] + m["backward"] for m in rows) == 1 and set(rows[0]) == {
        "minute_utc", "forward", "backward", "people_max", "people_mean"}     # never the source address
    assert video not in c.get("/api/live").get_data(as_text=True)


def test_live_page_without_a_source_says_how_to_plug_one(tmp_path):
    from app import create_app, db
    from app.live import Live
    con = db.connect(tmp_path / "t.sqlite")
    app = create_app({"DB": tmp_path / "t.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": object(), "SCHEDULER": False,
                      "LIVE": Live(con, None, source="")})
    page = app.test_client().get("/live").get_data(as_text=True)
    assert "FLOWVIEW_VIDEO" in page
    assert app.test_client().get("/live/stream").status_code == 404


def test_live_stream_seats_are_limited_and_freed():
    from app.live import MAX_VIEWERS, Live
    live = Live(None, None, source="x.mp4")
    live._stop.set()                               # frames() ends at once: only the seats are tested
    assert all(live.open_stream() for _ in range(MAX_VIEWERS)) and not live.open_stream()
    list(live.frames())
    assert live.viewers == MAX_VIEWERS - 1 and live.open_stream()


def test_a_stream_ends_and_frees_its_seat_when_the_video_ends():
    import threading

    from app.live import Live
    live = Live(None, None, source="x.mp4")
    live.jpeg = b"jpeg"
    live._thread = threading.Thread(target=lambda: None)
    live._thread.start()
    live._thread.join()                            # the capture is over, the viewer is still connected
    assert live.open_stream()
    assert list(live.frames()) == [] and live.viewers == 0
