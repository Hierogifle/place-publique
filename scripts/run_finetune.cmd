@echo off
rem Step 3b chain: COCO weights on the validation tiles, then the Optuna search (logs in data/reference/baseline).
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
set MLFLOW_DISABLE_AGENT_HINT=1
rem (base already measured: data/reference/baseline/train/base_val.json)
.venv\Scripts\python.exe -m flowview.finetune search 10 6 > data\reference\baseline\finetune_search.log 2>&1
