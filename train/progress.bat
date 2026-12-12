@echo off
rem Live training progress window (ASCII only; refresh loop inside the python script)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title Piper Training Progress
D:\claudeFile\20261212-piper-plus\.venv\Scripts\python.exe -u D:\claudeFile\20261212-piper-plus\scripts\train_progress.py
pause
