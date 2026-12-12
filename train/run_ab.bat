@echo off
rem Export A/B test wavs for selected checkpoints (all ASCII on purpose)
cd /d D:\claudeFile\20261212-piper-plus
set PYTHONIOENCODING=utf-8

powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output\checkpoints\epoch=24-step=950.ckpt" -Name epoch024
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output\checkpoints\epoch=99-step=3800.ckpt" -Name epoch099
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output\checkpoints\epoch=199-step=7600.ckpt" -Name epoch199
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output\checkpoints\epoch=299-step=11400.ckpt" -Name epoch299
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output\checkpoints\last.ckpt" -Name epoch499
if errorlevel 1 exit /b 1
echo ALL_AB_DONE
