"""Measure the time and GPU memory of a short training run (1 epoch on 10 % of the training tiles)."""
import time

import torch

from flowview import finetune as ft


def main():
    t = time.time()
    out = ft.train({"fraction": 0.1, "val": False}, 1, "speedtest")
    print("seconds", round(time.time() - t), "max GPU memory (GB)", round(torch.cuda.max_memory_reserved() / 1e9, 2))
    print({k: v for k, v in out.items() if k != "curve"})


if __name__ == "__main__":  # Windows: dataloader workers re-import this file
    main()
