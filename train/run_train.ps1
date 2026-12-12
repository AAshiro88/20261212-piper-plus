# Fine-tune piper-plus (tsukuyomi.ckpt -> Kugimiya-style voice) on RTX 3050 8GB.
# Encapsulated per project spec: standalone script + log + resume support.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File run_train.ps1              # first run (weights-only from tsukuyomi.ckpt)
#   powershell -ExecutionPolicy Bypass -File run_train.ps1 -Resume <ckpt path>   # resume interrupted training
#
# Key hyper-parameters (each deviation from upstream template is documented in PROJECT.md):
#   --base_lr 2e-5 --disable_auto_lr_scaling : conservative fine-tune LR (spec: 1e-5 ~ 2e-5)
#   --batch-size 8                            : raised from upstream Template B's 4 after measuring
#                                               2.7GB/8GB VRAM + 41% GPU util at batch 4 (GPU starved)
#   --no-wavlm                                : 8GB VRAM; WavLM discriminator needs 1-2GB extra
#   --precision 16-mixed                      : bf16-mixed crashed at validation (cuFFT
#                                               rejects BFloat16 STFT on this torch/CUDA);
#                                               upstream guide lists 16-mixed for pre-Ada GPUs
#   --validation-split 0.1                    : spec requires 90/10 train/val split
#   --max_epochs 500                          : same as the base model's own fine-tune
#   --checkpoint-epochs 25 / val 25           : frequent checkpoints for A/B listening + rollback

param(
    [string]$Resume = ""
)

# NOTE: must stay "Continue" - with "Stop", PowerShell 5.1 treats any stderr
# line from the native python process (e.g. harmless "triton not found"
# warning) as a terminating NativeCommandError and kills the training run.
$ErrorActionPreference = "Continue"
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
    "--precision", "16-mixed",
    "--max_epochs", "500",
    "--batch-size", "8",
    "--samples-per-speaker", "4",
    "--checkpoint-epochs", "25",
    "--quality", "medium",
    "--no-wavlm",
    "--validation-split", "0.1",
    "--base_lr", "2e-5", "--disable_auto_lr_scaling",
    "--ema-decay", "0.9995",
    "--max-phoneme-ids", "400",
    "--val-every-n-epochs", "25",
    "--audio-log-epochs", "25",
    "--num-workers", "4",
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
