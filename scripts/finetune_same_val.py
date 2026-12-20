"""COCO weights and the best Optuna trial, measured by the same call on the same validation tiles."""
import json

from flowview import finetune as ft

if __name__ == "__main__":
    trial = ft.RUNS / "nowarmup-trial-03" / "weights" / "best.pt"
    out = {"COCO": ft.baseline_val(), "essai 3": ft.baseline_val(str(trial), "trial-03-val")}
    (ft.RUNS / "same_val.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
