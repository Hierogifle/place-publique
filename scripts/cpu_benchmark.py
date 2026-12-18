"""Time the service's own counting path on the processor only (notes_cpu.md).

Same code as the running service (app.inference: Detector + count, configs/detector.json), on the fixed timing
sample of flowview.compare (two day images per camera from the test half), with a given number of CPU threads.
Writes data/reference/baseline/cpu_service.json (kept out of Git). No image is written or shown.

    python scripts/cpu_benchmark.py 8 4 2 1                           # service model (configs/detector.json), per thread count
    python scripts/cpu_benchmark.py --weights models/yolo26n.pt 8 4   # same path, another model
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT = Path("data/reference/baseline/cpu_service.json")


def main(threads: list[int], weights: str | None = None) -> int:
    import torch
    from PIL import Image

    from app.inference import Detector, count, settings
    from flowview import evaluate as ev
    from flowview import study
    from flowview.compare import timing_files
    from flowview.preannotate import tiles
    from flowview.zones import load_zones, touches, without_removed, zone_bounds

    s = study.setup()
    files = timing_files(s)
    cfg = settings()
    cams = load_zones(ev.ZONES)
    out = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    for n in threads:
        torch.set_num_threads(n)
        det = Detector(weights=weights, device="cpu")
        img0 = Image.open(ev.IMAGES / files[0]).convert("RGB")
        count(img0, det, ["personne"], ev.CAMERA[files[0][:3]])                  # load and warm up
        # Ultralytics resets PyTorch to min(8, CPUs - 1) threads when it loads the model: set ours afterwards
        torch.set_num_threads(n)
        rows = []
        for f in files:
            img = Image.open(ev.IMAGES / f).convert("RGB")
            key = ev.CAMERA[f[:3]]
            bounds = zone_bounds(without_removed(cams[key]), img.size, margin=True)
            n_tiles = sum(touches(w, bounds) for w in tiles(img.width, img.height, cfg["tile"], 0.25))
            t = time.perf_counter()
            count(img, det, ["personne"], key)
            rows.append({"file": f, "camera": f[:3], "size": list(img.size), "tiles": n_tiles,
                         "seconds": time.perf_counter() - t})
            print(f"{n} threads  {f[:3]}  {n_tiles:3d} tiles  {rows[-1]['seconds']:6.1f} s", flush=True)
        key = f"{Path(weights or cfg['weights']).stem}-{n}"          # e.g. yolo26s-8: one entry per model and thread count
        out[key] = {"threads": torch.get_num_threads(), "torch": torch.__version__, "cpu": os.cpu_count(),
                    "weights": weights or cfg["weights"], "imgsz": cfg["imgsz"], "tile": cfg["tile"], "images": rows}
        OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    w = None
    if args[:1] == ["--weights"]:
        w, args = args[1], args[2:]
    sys.exit(main([int(a) for a in args] or [os.cpu_count() or 4], w))
