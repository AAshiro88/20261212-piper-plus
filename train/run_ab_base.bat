@echo off
rem Export A/B test wavs for base-retrain checkpoints (ASCII only)
cd /d D:\claudeFile\20261212-piper-plus
set PYTHONIOENCODING=utf-8

powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=49-step=3800.ckpt" -Name base_epoch049
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=99-step=7600.ckpt" -Name base_epoch099
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=149-step=11400.ckpt" -Name base_epoch149
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=199-step=15200.ckpt" -Name base_epoch199
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=299-step=22800.ckpt" -Name base_epoch299
if errorlevel 1 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File train\export_and_test.ps1 -Checkpoint "train\output_base\checkpoints\epoch=399-step=30400.ckpt" -Name base_epoch399
if errorlevel 1 exit /b 1
echo ALL_BASE_AB_DONE
