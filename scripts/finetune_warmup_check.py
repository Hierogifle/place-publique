"""Check: does the warmup (bias learning rate 0.1) cause the drop below the COCO weights after the first epoch?
Trial 3's hyperparameters, one epoch on 30 % of the tiles, without warmup (epochs=1 gives warmup_epochs=0)."""
import json

from flowview import finetune as ft


def main():
    import sys
    ft.HEAD = sys.argv[1] if len(sys.argv) > 1 else "coco80"
    p = {"optimizer": "AdamW", "lr0": 0.00016448379557470428, "freeze": 10, "mosaic": 0.0721581916027414,
         "scale": 0.35786094746588976, "hsv_v": 0.11720380497537314, "fraction": 0.3}
    out = ft.train(p, 1, f"check-no-warmup-{ft.HEAD}")
    print(json.dumps({k: v for k, v in out.items() if k != "curve"}))


if __name__ == "__main__":
    main()
