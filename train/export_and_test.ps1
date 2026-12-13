# Export a checkpoint to ONNX and synthesize the 6 fixed test sentences (3 zh + 3 ja).
# Used for the "before" baseline (tsukuyomi.ckpt) and for A/B checks of training checkpoints.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File export_and_test.ps1 -Checkpoint <path.ckpt> -Name <folder name>
# Output:
#   train\ab\<Name>\*.wav + model.onnx + config.json
#
# NOTE: this script is ASCII-only on purpose. Windows PowerShell 5.1 reads BOM-less
# files as ANSI, so the CJK test sentences live in test_sentences.json (UTF-8)
# and are loaded with an explicit encoding.

param(
    [Parameter(Mandatory = $true)][string]$Checkpoint,
    [string]$Name = "test",
    [switch]$NoUnify   # export without emb_lang unification (zh-noise experiment)
)

$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $project ".venv\Scripts\python.exe"
$abDir = Join-Path $project ("train\ab\" + $Name)
$tsukuyomiConfig = Join-Path $project "train\tsukuyomi_config.json"
$sentencesFile = Join-Path $project "train\test_sentences.json"

if (-not (Test-Path $Checkpoint)) { throw "checkpoint not found: $Checkpoint" }
New-Item -ItemType Directory -Force -Path $abDir | Out-Null

$env:PYTHONIOENCODING = "utf-8"
# NOTE: must be "-1", NOT empty string. Windows does not allow empty env vars,
# so PowerShell deletes the variable and the GPUs stay visible; then
# load_from_checkpoint (no map_location) restores weights onto cuda:0 and the
# ONNX trace crashes with a cpu/cuda device mismatch.
$env:CUDA_VISIBLE_DEVICES = "-1"   # hide all GPUs -> export / inference on CPU

# 1) export checkpoint -> ONNX (FP16, EMA + stochastic, emb_lang unified automatically)
$exportArgs = @("-m", "piper_train.export_onnx")
if ($NoUnify) { $exportArgs += "--no-unify-emb-lang" }
$exportArgs += @($Checkpoint, (Join-Path $abDir "model.onnx"))
& $venvPython @exportArgs
if ($LASTEXITCODE -ne 0) { throw "export_onnx failed" }

$configSource = Join-Path $abDir "model.onnx.json"
if (-not (Test-Path $configSource)) { Copy-Item $tsukuyomiConfig (Join-Path $abDir "config.json") }
else { Copy-Item $configSource (Join-Path $abDir "config.json") }

# 2) load test sentences (UTF-8 JSON, not embedded here - see NOTE above)
$raw = [IO.File]::ReadAllText($sentencesFile, [Text.Encoding]::UTF8)
$sentences = $raw | ConvertFrom-Json

# 3) synthesize each sentence
# note: infer_onnx has no --output-filename flag; it writes a generated name
# into --output-dir, so we use a temp dir per sentence and rename the result.
$index = 1
foreach ($s in $sentences) {
    $tmpDir = Join-Path $abDir ("_tmp" + $index)
    New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
    & $venvPython -m piper_train.infer_onnx `
        --model (Join-Path $abDir "model.onnx") `
        --config (Join-Path $abDir "config.json") `
        --output-dir $tmpDir `
        --text $s.text `
        --language $s.lang `
        --speaker-id 0 `
        --noise-scale 0.5
    if ($LASTEXITCODE -ne 0) { throw ("inference failed: " + $s.text) }
    $produced = Get-ChildItem -Path $tmpDir -Filter *.wav | Select-Object -First 1
    if ($null -eq $produced) { throw ("no wav produced for sentence " + $index) }
    Move-Item $produced.FullName (Join-Path $abDir ("{0}_test{1}.wav" -f $Name, $index)) -Force
    Remove-Item $tmpDir -Recurse -Force
    $index++
}

Write-Host "done: $abDir"
