"""The step 2 demo in one command: a simulated webcam, the FlowView service, and the source cut.

    python scripts/demo.py                 # then add the camera in the page and drive the demo from the keyboard
    python scripts/demo.py --auto          # rehearsal: adds the camera, cuts the source, restores it, stops

Keyboard (interactive mode): c = cut the source, r = restore it, s = status, q = quit.
Each run starts from an empty base in data/demo/ (keep the previous one with --keep).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAMERAS = {"ARC": ("Arcabulle", "Arc 1800, télésiège de l'Arcabulle", "arcabulle"),
           "GRZ": ("Grizzly", "Peisey-Vallandry, télésiège du Grizzly", "grizzly"),
           "MTB": ("Mont-Blanc", "Les Arcs, télésiège du Mont-Blanc", "mont-blanc")}


def http(method: str, url: str, data: dict | None = None, timeout: float = 5):
    body = urllib.parse.urlencode(data, doseq=True).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw[:1] in (b"[", b"{") else raw


def wait_until_up(url: str, seconds: float = 120) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            http("GET", url)
            return
        except OSError:
            time.sleep(1)
    raise SystemExit(f"{url} did not answer within {seconds:.0f} s")


class Demo:
    def __init__(self, a: argparse.Namespace):
        self.a = a
        self.app = f"http://127.0.0.1:{a.port}"
        self.cam_url = f"http://127.0.0.1:{a.replay_port}/cam.jpg"
        self.procs: list[subprocess.Popen] = []
        self.stop = threading.Event()

    def start(self) -> None:
        data = ROOT / self.a.data
        if data.exists() and not self.a.keep:
            shutil.rmtree(data)
        env = os.environ | {"FLOWVIEW_ALLOW_LOCAL": "1", "FLOWVIEW_DATA": str(data), "FLOWVIEW_PORT": str(self.a.port),
                            "PYTHONIOENCODING": "utf-8"}
        logs = data.parent / f"{data.name}_logs"
        logs.mkdir(parents=True, exist_ok=True)
        for name, cmd in (("replay", [sys.executable, "scripts/replay.py", self.a.camera, "--port", str(self.a.replay_port)]),
                          ("app", [sys.executable, "-m", "app"])):
            out = open(logs / f"{name}.log", "w", encoding="utf-8")  # noqa: SIM115 - closed with the process
            self.procs.append(subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT))
        wait_until_up(self.app + "/api/cameras")
        print(f"FlowView : {self.app}")
        shown = logs.relative_to(ROOT) if logs.is_relative_to(ROOT) else logs      # --data may be outside the repo
        print(f"Webcam simulée : {self.cam_url}  (logs dans {shown})")

    def cameras(self) -> list[dict]:
        return http("GET", self.app + "/api/cameras")

    def add_camera(self) -> None:
        name, location, zones_key = CAMERAS[self.a.camera.upper()]      # the zones must match the replayed images
        http("POST", self.app + "/cameras/new", {
            "name": f"{name} (rejeu)", "url": self.cam_url, "location": location,
            "zones_key": zones_key, "classes": ["personne"], "interval_s": str(self.a.interval)})

    def counts(self) -> tuple[int, int, int]:
        """(measures, ok, no_data) of the first camera."""
        cams = self.cameras()
        if not cams:
            return 0, 0, 0
        s = http("GET", f"{self.app}/api/cameras/{cams[0]['id']}/series?limit=1000")
        return len(s), sum(p["status"] == "ok" for p in s), sum(p["status"] == "no_data" for p in s)

    def source(self, on: bool) -> None:
        http("POST", f"http://127.0.0.1:{self.a.replay_port}/{'on' if on else 'off'}")
        print(f"[{time.strftime('%H:%M:%S')}] source {'rétablie' if on else 'coupée'} ; mesures, réussies, pas de donnée : {self.counts()}")

    def auto(self) -> None:
        self.add_camera()
        print(f"Caméra ajoutée, une mesure toutes les {self.a.interval} s. Coupure après {self.a.cut_after} mesures réussies.")
        while not self.stop.is_set() and self.counts()[1] < self.a.cut_after:
            time.sleep(2)
        self.source(False)
        time.sleep(self.a.cut_for)
        self.source(True)
        while not self.stop.is_set() and self.counts()[1] < self.a.stop_after:
            time.sleep(2)
        n, ok, gap = self.counts()
        print(f"Fin : {n} mesures, {ok} réussies, {gap} « pas de donnée ».")
        verdict = ok >= 48 and gap >= 1
        print("Critère du palier 2 :", "tenu" if verdict else f"non tenu (il faut au moins 48 mesures réussies, {ok} ici)")

    def interactive(self) -> None:
        print("Ajoutez la caméra dans la page (« Ajouter une caméra »), avec l'adresse ci-dessus.")
        print("Clavier : c = couper la source, r = la rétablir, s = état, q = quitter.")
        for line in sys.stdin:
            cmd = line.strip().lower()
            if cmd == "c":
                self.source(False)
            elif cmd == "r":
                self.source(True)
            elif cmd == "s":
                print("mesures, réussies, pas de donnée :", self.counts())
            elif cmd == "q":
                break

    def close(self) -> None:
        self.stop.set()
        for p in self.procs:
            p.terminate()
        for p in self.procs:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--auto", action="store_true", help="add the camera and run the cut scenario by itself")
    ap.add_argument("--camera", default="ARC", help="reference images to replay: ARC, GRZ or MTB")
    ap.add_argument("--interval", type=int, default=12, help="seconds between two measures")
    ap.add_argument("--cut-after", type=int, default=30, help="auto: cut after this many successful measures")
    ap.add_argument("--cut-for", type=int, default=50, help="auto: seconds without source")
    ap.add_argument("--stop-after", type=int, default=50, help="auto: stop after this many successful measures")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--replay-port", type=int, default=8790)
    ap.add_argument("--data", default="data/demo", help="service data folder (emptied unless --keep)")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    demo = Demo(a)
    try:
        demo.start()
        demo.auto() if a.auto else demo.interactive()
    except KeyboardInterrupt:
        pass
    finally:
        demo.close()


if __name__ == "__main__":
    main()
