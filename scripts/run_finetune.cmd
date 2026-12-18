@echo off
rem Step 3b chain: COCO weights on the validation tiles, then the Optuna search (logs in data/reference/baseline).
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
set MLFLOW_DISABLE_AGENT_HINT=1
.venv\Scripts\python.exe -m flowview.finetune base > data\reference\baseline\finetune_base.log 2>&1
.venv\Scripts\python.exe -m flowview.finetune search 10 6 > data\reference\baseline\finetune_search.log 2>&1
