@echo off
rem Step 3a: the YOLO26s structure grid on the tuning half (resumes from the raw cache).
set PYTHONPATH=.
set PYTHONIOENCODING=utf-8
.venv\Scripts\python.exe -m flowview.tune_usage grid tune >> data\reference\baseline\raw\grid_tune.log 2>&1
