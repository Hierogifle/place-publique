@echo off
rem Step 3b, final training: the best Optuna hyperparameters on every training tile (log in data/reference/baseline).
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
set MLFLOW_DISABLE_AGENT_HINT=1
.venv\Scripts\python.exe -m flowview.finetune final 15 > data\reference\baseline\finetune_final.log 2>&1
