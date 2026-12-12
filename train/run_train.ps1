# Fine-tune piper-plus (tsukuyomi.ckpt -> Kugimiya-style voice) on RTX 3050 8GB.
# Encapsulated per project spec: standalone script + log + resume support.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File run_train.ps1              # first run (weights-only from tsukuyomi.ckpt)
#   powershell -ExecutionPolicy Bypass -File run_train.ps1 -Resume <ckpt path>   # resume interrupted training
#
# Key hyper-parameters (each deviation from upstream template is documented in PROJECT.md):
#   --base_lr 2e-5 --disable_auto_lr_scaling : conservative fine-tune LR (spec: 1e-5 ~ 2e-5)
#   --batch-size 4                            : upstream Template B value for small datasets
#   --no-wavlm                                : 8GB VRAM; WavLM discriminator needs 1-2GB extra
#   --precision bf16-mixed                    : RTX 3050 is Ampere (sm_86), native BF16
#   --max_epochs 500                          : same as the base model's own fine-tune
#   --checkpoint-epochs 25 / val 25           : frequent checkpoints for A/B listening + rollback

param(
    [string]$Resume = ""
)

$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $project ".venv\Scripts\python.exe"
$dataset = Join-Path $project "work\dataset_ft"
$tsukuyomiCkpt = Join-Path $project "train\tsukuyomi.ckpt"
$outputDir = Join-Path $project "train\output"
$log = Join-Path $project "train\train.log"

if (-not (Test-Path $venvPython)) { throw "python not found: $venvPython" }
if (-not (Test-Path (Join-Path $dataset "dataset.jsonl"))) { throw "dataset not prepared: $dataset" }

$env:WANDB_MODE = "disabled"        # no wandb account; TensorBoard only
$env:PYTHONIOENCODING = "utf-8"

$trainArgs = @(
    "-m", "piper_train",
    "--dataset-dir", $dataset,
    "--prosody-dim", "16",
    "--accelerator", "gpu", "--devices", "1",
    "--precision", "bf16-mixed",
    "--max_epochs", "500",
    "--batch-size", "4",
    "--samples-per-speaker", "4",
    "--checkpoint-epochs", "25",
    "--save-top-k", "3",
    "--quality", "medium",
    "--base_lr", "2e-5", "--disable_auto_lr_scaling",
    "--ema-decay", "0.9995",
    "--max-phoneme-ids", "400",
    "--val-every-n-epochs", "25",
    "--audio-log-epochs", "25",
    "--num-workers", "2",
    "--seed", "1234",
    "--default_root_dir", $outputDir
)

if ($Resume -ne "") {
    $startFrom = $Resume
}
else {
    $startFrom = $tsukuyomiCkpt   # weights-only fine-tune start (no optimizer state)
}
$trainArgs += @("--resume_from_checkpoint", $startFrom)

Add-Content -Path $log -Value ("=== run started {0} | resume_from: {1} ===" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $startFrom)
& $venvPython @trainArgs *>> $log
exit $LASTEXITCODE
