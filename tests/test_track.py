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
        "minute_utc", "forward", "backward", "people_max", "people_mean", "still_share", "present"}  # never the address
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


def test_livecams_are_chosen_by_key_and_an_unknown_one_is_refused(monkeypatch):
    import pytest

    from app.live import from_env
    monkeypatch.delenv("FLOWVIEW_VIDEO", raising=False)
    monkeypatch.delenv("FLOWVIEW_LIVECAMS", raising=False)
    assert [c["key"] for c in from_env(scheduled=True)] == ["vagere", "arc-2000", "varet"]   # the service follows them
    assert from_env(scheduled=False) == []                                              # tests and tools do not
    monkeypatch.setenv("FLOWVIEW_LIVECAMS", "varet")
    monkeypatch.setenv("FLOWVIEW_VIDEO", "clip.mp4")
    assert [c["key"] for c in from_env(scheduled=True)] == ["varet", "video"]
    monkeypatch.setenv("FLOWVIEW_LIVECAMS", "vagere,nowhere")
    with pytest.raises(ValueError):
        from_env(scheduled=True)


def test_resolve_leaves_plain_sources_and_refuses_a_bad_youtube_id():
    import pytest

    from app.live import resolve
    assert resolve("rtsp://cam/1") == "rtsp://cam/1" and resolve("clip.mp4") == "clip.mp4"
    with pytest.raises(ValueError):
        resolve("youtube:../../etc")


def test_a_youtube_livecam_counts_the_frames_of_the_operators_tab_and_never_asks_youtube(tmp_path, monkeypatch):
    """YouTube refuses the stream address to the service (18/12/2026): the browser plays the live, the page sends the
    frames of the shared tab, and they are tracked and counted as a stream's."""
    import time

    import cv2
    import numpy as np
    import pytest

    from app import create_app, db
    from app import live as live_mod
    from app.live import Live

    def no_youtube(source):
        raise AssertionError("the service asked YouTube")
    monkeypatch.setattr(live_mod, "resolve", no_youtube)
    monkeypatch.delenv("FLOWVIEW_LIVECAM_INPUT", raising=False)

    class Walker:                     # one person walking right, 8 px per analysed frame
        def detect(self, img, camera=None):
            self.i = getattr(self, "i", -1) + 1
            x = 10 + 8 * (self.i % 40)
            return [("personne", 0.9, [x, 40, x + 12, 80])]

    con = db.connect(tmp_path / "t.sqlite")
    live = Live(con, Walker(), source="youtube:SXXHa5SoAHo", line="0.5,0,0.5,1", key="vagere", name="Vagère")
    live.idle_fps = 1000                                           # every frame sent is analysed
    app = create_app({"DB": tmp_path / "t.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": Walker(), "SCHEDULER": False,
                      "LIVES": [live]})
    c = app.test_client()
    page = c.get("/live/vagere").get_data(as_text=True)
    assert "Partager son onglet" in page and "/live/vagere/source" in page
    assert "youtube.com/embed/SXXHa5SoAHo" in c.get("/live/vagere/source").get_data(as_text=True)
    assert not c.get("/api/live/vagere").get_json()["sharing"]

    jpeg = cv2.imencode(".jpg", np.full((120, 320, 3), 200, np.uint8))[1].tobytes()
    for _ in range(60):
        assert c.post("/live/vagere/frame", data=jpeg, content_type="image/jpeg").status_code == 204
        time.sleep(0.01)
    for _ in range(100):
        if live.snapshot()["backward"]:
            break
        time.sleep(0.05)
    r = c.get("/api/live/vagere").get_json()
    assert r["sharing"] and r["input"] == "onglet" and r["backward"] >= 1 and not r["error"]
    assert c.post("/live/vagere/frame/end").status_code == 204
    assert not c.get("/api/live/vagere").get_json()["sharing"]
    assert c.post("/live/vagere/frame", data=b"not an image", content_type="image/jpeg").status_code == 400
    assert c.post("/live/vagere/frame", data=b"", content_type="image/jpeg").status_code == 413
    live.stop()
    live._thread.join(timeout=5)
    assert db.live_minutes(con, "vagere")                          # stored under the livecam, as before

    monkeypatch.setenv("FLOWVIEW_LIVECAM_INPUT", "serveur")        # back to yt-dlp, on demand
    assert Live(None, None, source="youtube:SXXHa5SoAHo").tab is None
    monkeypatch.setenv("FLOWVIEW_LIVECAM_INPUT", "ailleurs")
    with pytest.raises(ValueError):
        Live(None, None, source="youtube:SXXHa5SoAHo")
    assert Live(None, None, source="rtsp://cam/1").tab is None     # a stream the service reads keeps its way


def test_recent_frames_are_walked_at_the_analysers_pace_and_the_end_is_noticed():
    from app.live import Recent

    class Cap:                       # 50 frames as fast as it can, then the stream ends
        def __init__(self):
            self.n = 0

        def read(self):
            self.n += 1
            return (self.n <= 50), self.n

    recent = Recent(Cap(), keep=20)
    recent.thread.join()
    assert recent.after(0) == (31, 31)                     # fallen behind: jumps to the oldest frame kept
    assert recent.after(31, step=5) == (36, 36)            # then steps by the video time the analysis took
    assert recent.after(48, step=5) == (50, 50)            # never past the newest
    assert recent.after(50, timeout=0.1) == (None, 50)     # ended: nothing newer


def test_a_cut_stream_is_opened_again_and_the_counts_carry_over(tmp_path, monkeypatch):
    import time

    import cv2
    import numpy as np

    from app import db
    from app.live import Live

    opened = []

    class Cap:                        # a stream of 120 frames, then cut
        def __init__(self, url):
            opened.append(url)
            self.n = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return {cv2.CAP_PROP_FPS: 25.0, cv2.CAP_PROP_FRAME_WIDTH: 320, cv2.CAP_PROP_FRAME_HEIGHT: 120}.get(prop, 0)

        def read(self):
            self.n += 1
            time.sleep(0.005)
            return (self.n <= 120), np.full((120, 320, 3), 200, np.uint8)

        def release(self):
            pass

    class Walker:                     # one person walking right, 8 px per analysed frame
        def detect(self, img, camera=None):
            self.i = getattr(self, "i", -1) + 1
            x = 10 + 8 * (self.i % 40)
            return [("personne", 0.9, [x, 40, x + 12, 80])]

    monkeypatch.setattr(cv2, "VideoCapture", Cap)
    con = db.connect(tmp_path / "t.sqlite")
    live = Live(con, Walker(), source="rtsp://cam/1", line="0.5,0,0.5,1", key="vagere", name="Vagère")
    live.retry_s, live.idle_fps = 0.01, 1000                       # a short fake stream: every frame is analysed
    live.start()
    for _ in range(200):
        if len(opened) >= 3:
            break
        time.sleep(0.02)
    live.stop()
    live._thread.join(timeout=5)
    assert len(opened) >= 3                                        # opened again after each cut
    assert live.snapshot()["backward"] >= 2                        # the totals go on across reconnections
    assert db.live_minutes(con, "vagere")                          # stored under the livecam, not the address


def test_each_livecam_has_its_own_page_stream_and_figures(tmp_path):
    from app import create_app, db
    from app.live import Live
    con = db.connect(tmp_path / "t.sqlite")
    lives = [Live(con, None, source="rtsp://a/1", key="vagere", name="Vagère", place="Arc 1800",
                  page="https://www.lesarcs.com/fr/livecams/livecam-vagere"),
             Live(con, None, source="rtsp://b/1", key="arc-2000", name="Arc 2000")]
    app = create_app({"DB": tmp_path / "t.sqlite", "MEDIA": tmp_path / "m", "DETECTOR": object(), "SCHEDULER": False,
                      "LIVES": lives})
    for lv in lives:
        lv.start = lambda: None                                    # no reading in this test
    c = app.test_client()
    page = c.get("/live").get_data(as_text=True)
    assert "Vagère" in page and "/live/arc-2000" in page and "livecam-vagere" in page and "rtsp://" not in page
    assert "/live/arc-2000/stream" in c.get("/live/arc-2000").get_data(as_text=True)
    r = c.get("/api/live/arc-2000").get_json()
    assert r["key"] == "arc-2000" and r["configured"] and "rtsp" not in str(r)
    assert c.get("/live/nowhere").status_code == 404


def test_camera_motion_pauses_while_the_view_slides_and_resumes_once_still():
    import numpy as np

    from flowview.track import CameraMotion
    rng = np.random.default_rng(0)
    scene = (rng.random((180, 1200)) * 255).astype(np.uint8)
    scene = np.repeat(np.repeat(scene, 4, 0)[:, :, None], 3, 2)            # coarse texture, 720 px high
    motion = CameraMotion()
    view = lambda x: np.ascontiguousarray(scene[:, x:x + 1280])
    assert motion.update(view(0))                                          # nothing to compare yet
    assert all(motion.update(view(x)) for x in range(24, 600, 24))         # panning 24 px a frame: moving
    states = [motion.update(view(576)) for _ in range(8)]                  # stopped
    assert states[:4] == [True] * 4 and not any(states[6:])                # counts again after a few still frames
    blank = CameraMotion()
    assert [blank.update(np.full((90, 160, 3), 50, np.uint8)) for _ in range(7)][-1] is False


def test_a_touring_livecam_counts_no_passage_while_it_turns(tmp_path, monkeypatch):
    import time

    import cv2
    import numpy as np

    from app import db
    from app.live import Live
    rng = np.random.default_rng(1)
    scene = np.repeat(np.repeat((rng.random((60, 400)) * 255).astype(np.uint8), 2, 0)[:, :, None], 3, 2)

    class Cap:                        # the camera pans 6 px a frame over a still scene, then the stream ends
        def __init__(self, url):
            self.n = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return {cv2.CAP_PROP_FPS: 25.0, cv2.CAP_PROP_FRAME_WIDTH: 320, cv2.CAP_PROP_FRAME_HEIGHT: 120}.get(prop, 0)

        def read(self):
            self.n += 1
            time.sleep(0.01)
            x = 6 * self.n
            return self.n <= 70, np.ascontiguousarray(scene[:, x:x + 320]) if x + 320 <= 800 else None

        def release(self):
            pass

    class Sign:                       # a sign the detector takes for a person: it slides with the view
        def __init__(self):
            self.i = 0

        def detect(self, img, camera=None):
            self.i += 1
            x = 300 - 6 * self.i
            return [("personne", 0.9, [x, 40, x + 12, 80])] if x > 0 else []

    monkeypatch.setattr(cv2, "VideoCapture", Cap)
    con = db.connect(tmp_path / "t.sqlite")
    live = Live(con, Sign(), source="rtsp://cam/1", line="0.5,0,0.5,1", key="arc-2000", name="Arc 2000", tour=True)
    live.retry_s = 60
    live.start()
    for _ in range(300):
        if live.snapshot()["error"]:                                       # the stream ended: "reconnexion"
            break
        time.sleep(0.02)
    live.stop()
    live._thread.join(timeout=5)
    s = live.snapshot()
    assert s["forward"] + s["backward"] == 0                               # the sign crossed the line, nobody walked
    rows = db.live_minutes(con, "arc-2000")
    assert rows and rows[0]["still_share"] < 0.2


def test_a_person_keeps_one_number_while_the_camera_pans():
    import numpy as np

    from flowview.track import CameraMotion, Tracker
    rng = np.random.default_rng(2)
    scene = np.repeat(np.repeat((rng.random((90, 700)) * 255).astype(np.uint8), 4, 0), 4, 1)   # 360 x 2800 px
    scene = np.repeat(scene[:, :, None], 3, 2)
    person = (1500, 200, 1530, 280)                  # standing still in the scene, 30 x 80 px

    def run(compensate):
        motion, tracker, ids = CameraMotion(), Tracker(), set()
        for k in range(20):
            x = 60 * min(k, 10)                      # the camera turns 60 px a frame, then stops, as a livecam does
            frame = np.ascontiguousarray(scene[:, x:x + 1280])
            motion.update(frame)
            if compensate:
                tracker.pan(motion.dx, motion.dy)
            box = (person[0] - x, person[1], person[2] - x, person[3])
            if box[0] >= 0:
                ids |= {t.id for t in tracker.step([(0.9, box)])}
        return ids, tracker._next - 1               # numbers shown, numbers created

    assert run(compensate=True) == ({1}, 1)         # one person, one number, from start to end
    _, made = run(compensate=False)
    assert made >= 10                               # without it, each jump of the view starts a new person


def test_a_view_seen_again_replaces_its_count_and_is_never_added():
    import numpy as np

    from flowview.track import ViewBook
    rng = np.random.default_rng(5)
    village, entrance = ((rng.random((54, 96)) * 255).astype(np.uint8) for _ in range(2))
    big = lambda g: np.repeat(np.repeat(g, 20, 0), 20, 1)          # a 1920 x 1080 frame
    book = ViewBook()

    a = book.match(big(village)); book.seen(a, [6, 6, 5, 6], t=0)   # 6 people at the village
    b = book.match(big(entrance)); book.seen(b, [0, 0], t=20)       # nobody at the entrance
    assert a is not b and book.present(now=30) == 6
    back = book.match(big(np.roll(village, 2, axis=1)))               # the camera comes back, 2 px off
    assert back is a and a["stops"] == 2
    book.seen(a, [5, 5, 5], t=40)                                    # one of the 6 walked off...
    c = book.match(big(entrance)); book.seen(c, [1, 1], t=60)        # ...to the entrance
    assert c is b and book.present(now=70) == 6                      # 5 + 1, not 6 + 6 + 5 + 1
    assert book.present(now=60 + 901) is None                        # nothing seen lately: no figure


def test_views_learnt_once_are_found_again_after_a_restart(tmp_path):
    import numpy as np

    from flowview.track import ViewBook
    rng = np.random.default_rng(6)
    frames = [(rng.random((540, 960)) * 255).astype(np.uint8) for _ in range(3)]
    book = ViewBook()
    for f in frames:
        book.match(f)
    book.views[1]["name"] = "Entrée de la station"
    book.save(tmp_path / "v.npz")
    again = ViewBook()
    again.load(tmp_path / "v.npz")
    assert again.match(frames[1])["name"] == "Entrée de la station" and len(again.views) == 3


def test_a_view_under_another_light_is_one_view_once_a_person_joins_them(tmp_path):
    import numpy as np

    from flowview.track import ViewBook
    rng = np.random.default_rng(7)
    lit, other = ((rng.random((540, 960)) * 255).astype(np.uint8) for _ in range(2))
    dark = lit.copy()
    dark[:, 480:] = 0                                    # the lights of one half go off at midnight
    book = ViewBook(min_corr=0.5)
    square = book.match(lit)
    square["name"] = "Place"
    book.match(other)
    after = book.match(dark)
    assert after is not square                           # unknown look: a new view, honestly
    book.seen(square, [3], t=0)
    book.seen(after, [2], t=10)
    assert book.present(now=20) == 5                     # counted twice until a person joins them...
    book.merge(after["id"], square["id"])
    assert book.present(now=20) == 2 and len(book.views) == 2      # ...then once, with the latest count
    book.save(tmp_path / "b.npz")
    again = ViewBook(min_corr=0.5)
    again.load(tmp_path / "b.npz")
    assert again.match(dark)["name"] == "Place" and again.match(lit)["name"] == "Place"


def test_the_shown_video_moves_each_box_by_its_speed_to_the_frame_on_screen():
    import numpy as np

    from app.live import certainty_bgr, draw_result
    frame = np.zeros((720, 1280, 3), np.uint8)
    result = {"no": 10, "w": 1920, "moving": False, "line": ((960, 0), (960, 1080)),
              "tracks": [((300, 300, 330, 390), (6.0, 0.0), 0.9)]}
    same = draw_result(frame, result, 10)
    later = draw_result(frame, result, 12)                     # two frames after the analysis: 12 px further right
    k = 1280 / 1920
    assert same[int(300 * k), int(300 * k)].any() and not later[int(300 * k), int(300 * k) - 1].any()
    assert later[int(300 * k), int((300 + 12) * k)].any()
    assert not same[:, int(960 * k)].any()                     # no counting line drawn over the video any more
    assert draw_result(frame, None, 3) is frame                # no analysis yet: the frame as it is
    _, g, r = certainty_bgr(0.9)
    assert g > r                                               # sure: green
    _, g, r = certainty_bgr(0.15)
    assert r > g                                               # least sure kept: red


def test_each_frame_shown_gets_the_analysis_made_on_it_not_a_later_one():
    from app.live import result_for
    results = [{"no": n} for n in (100, 102, 104, 106, 108)]   # the analysis runs ahead of the frames shown
    assert result_for(results, 103)["no"] == 102
    assert result_for(results, 108)["no"] == 108
    assert result_for(results, 90)["no"] == 100                # older than every analysis kept: the oldest one
    assert result_for([], 5) is None


def test_a_watched_livecam_is_analysed_at_full_pace_and_the_others_slowly(monkeypatch):
    import time

    import cv2
    import numpy as np

    from app.live import Live

    class Cap:                        # 25 frames a second, with time stamps, as a YouTube live gives them
        def __init__(self, url):
            self.n = 0

        def isOpened(self):
            return True

        def get(self, prop):
            return {cv2.CAP_PROP_FPS: 25.0, cv2.CAP_PROP_FRAME_WIDTH: 160, cv2.CAP_PROP_FRAME_HEIGHT: 90,
                    cv2.CAP_PROP_POS_MSEC: self.n * 40.0}.get(prop, 0)

        def read(self):
            self.n += 1
            return self.n <= 400, np.full((90, 160, 3), 100, np.uint8)

        def release(self):
            pass

    class Counter:
        n = 0

        def detect(self, img, camera=None):
            Counter.n += 1
            return []

    monkeypatch.setattr(cv2, "VideoCapture", Cap)
    live = Live(None, Counter(), source="rtsp://cam/1", key="vagere", name="Vagère")
    live._save = lambda: None
    live.start()
    time.sleep(1.2)
    idle = Counter.n                                          # nobody watches: about IDLE_FPS a second
    assert live.open_stream()                                 # someone opens the video
    frames = live.frames()
    t0, shown = time.perf_counter(), 0
    while time.perf_counter() - t0 < 1.5:
        next(frames)
        shown += 1
    busy = Counter.n - idle
    live.stop()
    frames.close()
    assert idle <= 6 and busy >= 25                           # every frame it can while watched (25 a second)
    assert shown >= 25                                        # the video plays at its own pace, not in jerks
    assert live.viewers == 0


def test_a_frame_between_two_analyses_gets_each_box_between_the_two():
    from app.live import boxes_at, results_around
    before = {"no": 10, "w": 1920, "tracks": [((100, 100, 130, 190), (1.0, 0.0), 0.5, 7),
                                              ((500, 100, 530, 190), (2.0, 0.0), 0.8, 8)]}
    after = {"no": 14, "w": 1920, "tracks": [((140, 100, 170, 190), (10.0, 0.0), 0.9, 7),     # 40 px in 4 frames
                                             ((900, 100, 930, 190), (0.0, 0.0), 0.7, 9)]}     # a new number
    assert results_around([before, after], 12) == (before, after)
    assert results_around([before, after], 10) == (before, None)                       # its own analysis: no need
    assert results_around([before], 12) == (before, None)                              # the next one not ready yet
    early = dict(boxes_at(before, 11, after))
    assert (110.0, 100.0, 140.0, 190.0) in early                  # a quarter of the way, not pushed by its old speed
    assert any(b[0] == 502 for b in early) and not any(b[0] == 900 for b in early)   # one side only: closest half
    late = boxes_at(before, 13, after)
    assert any(b[0] == 130 for b, _ in late) and any(b[0] == 900 for b, _ in late)
    assert not any(b[0] == 506 for b, _ in late)                 # lost after: not drawn on the half closest to it
    assert abs(dict(boxes_at(before, 12, after))[(120.0, 100.0, 150.0, 190.0)] - 0.7) < 1e-9   # certainty too
    assert boxes_at(before, 12)[0][0] == (102.0, 100.0, 132.0, 190.0)           # no analysis after: by its speed
    old = {"no": 5, "w": 1920, "tracks": [((0, 0, 10, 10), (1.0, 1.0), 0.5)]}  # tracks without a number still draw
    assert boxes_at(old, 7) == [((2.0, 2.0, 12.0, 12.0), 0.5)]


def test_the_video_delay_follows_the_measured_time_of_the_analyses():
    import time

    import app.live as live_mod
    from app.live import Live
    live = Live(None, None, "")
    assert live.show_lag == live_mod.SHOW_LAG_S
    now = time.perf_counter()
    live.lat.extend((now, n, 0.1, 0.4, True) for n in range(30))          # a frame waits 0.4 s for its next analysis
    live._tune_lag()
    assert abs(live.show_lag - (0.4 + live_mod.LAG_MARGIN_S)) < 1e-9       # grows at once
    live.lat.clear()
    live.lat.extend((now, n, 0.05, 0.08, True) for n in range(30))         # the graphics card is free again
    live._tune_lag()
    assert abs(live.show_lag - (0.43 - live_mod.LAG_EASE_S)) < 1e-9        # shrinks slowly: no jump in the video
    live.lat.clear()
    live.lat.extend((now, n, 0.1, 5.0, False) for n in range(30))          # measured while nobody watched: ignored
    before = live.show_lag
    live._tune_lag()
    assert live.show_lag == before
    live.lat.clear()
    live.lat.extend((now, n, 1.1, 2.3, True) for n in range(live_mod.LAG_MIN_SAMPLES))   # a CPU: 1 analysis a second
    live._tune_lag()
    assert abs(live.show_lag - 2.33) < 1e-9                                # set from a few analyses already
    assert live.show_buf.maxlen >= 30 * live_mod.SHOW_LAG_MAX              # and the frames fit in the buffer
    live.lat.clear()
    live.lat.extend((now, n, 5.0, 5.0, True) for n in range(30))
    live._tune_lag()
    assert live.show_lag == live_mod.SHOW_LAG_MAX                          # bounded
    lat = live.latency()
    assert lat["ready_ms"]["p50"] == 5000 and lat["cover_ms"]["n"] == 30 and lat["show_lag_ms"] == 3000
    assert lat["shown_ms"]["n"] == 0 and lat["late_share"] is None
