# Fine-tune piper-plus zs-v1 BASE (not tsukuyomi) -> Kugimiya-style voice, attempt 2.
# Follows the upstream recipe that produced tsukuyomi itself: base + ~11 min data + 500 epochs.
#
# Differences from attempt 1 (run_train.ps1, which the user judged "voice unlike, heavy artifacts"):
#   1. Start point: zs-v1 base.ckpt via --resume-from-multispeaker-checkpoint
#      (removes speaker projection, corrects emb_lang, auto-enables --freeze-dp;
#      attempt 1 used plain resume from tsukuyomi.ckpt with trainable DP = double fine-tune drift)
#   2. WavLM discriminator ENABLED (attempt 1 disabled it for VRAM; upstream claims it improves
#      perceptual quality - a likely cause of the mechanical artifacts; batch 4 keeps VRAM ~4.5GB)
#   3. Dataset: same work\dataset_ft (phoneme maps verified identical between tsukuyomi and base configs)
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File run_train_base.ps1              # first run
#   powershell -ExecutionPolicy Bypass -File run_train_base.ps1 -Resume <ckpt>   # resume

param(
    [string]$Resume = ""
)

# NOTE: must stay "Continue" - with "Stop", PowerShell 5.1 kills the run on harmless
# native stderr lines (see run_train.ps1 note).
$ErrorActionPreference = "Continue"
$project = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $project ".venv\Scripts\python.exe"
$dataset = Join-Path $project "work\dataset_ft"
$baseCkpt = Join-Path $project "train\zs\base.ckpt"
$outputDir = Join-Path $project "train\output_base"
$log = Join-Path $project "train\train_base.log"

if (-not (Test-Path $venvPython)) { throw "python not found: $venvPython" }
if (-not (Test-Path (Join-Path $dataset "dataset.jsonl"))) { throw "dataset not prepared: $dataset" }
if (-not (Test-Path $baseCkpt)) { throw "base checkpoint not found: $baseCkpt" }

$env:WANDB_MODE = "disabled"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"          # upstream doc: Windows Rich console output needs this

$trainArgs = @(
    "-m", "piper_train",
    "--dataset-dir", $dataset,
    "--prosody-dim", "16",
    "--accelerator", "gpu", "--devices", "1",
    "--precision", "16-mixed",
    "--max_epochs", "500",
    "--batch-size", "4",
    "--samples-per-speaker", "4",
    "--checkpoint-epochs", "25",
    "--quality", "medium",
    "--validation-split", "0.1",
    "--base_lr", "2e-5", "--disable_auto_lr_scaling",
    "--ema-decay", "0.9995",
    "--max-phoneme-ids", "400",
    "--val-every-n-epochs", "25",
    "--audio-log-epochs", "25",
    "--num-workers", "4",
    "--seed", "1234",
    "--resume-from-multispeaker-checkpoint", $baseCkpt,
    "--default_root_dir", $outputDir
)

if ($Resume -ne "") {
    # real resume of THIS run (optimizer state etc.)
    $trainArgs += @("--resume_from_checkpoint", $Resume)
}

Add-Content -Path $log -Value ("=== base run started {0} | transfer_from: {1} ===" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $baseCkpt)
& $venvPython @trainArgs *>> $log
exit $LASTEXITCODE
