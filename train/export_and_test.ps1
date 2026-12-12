# Export a checkpoint to ONNX and synthesize the 6 fixed test sentences (3 zh + 3 ja).
# Used for the "before" baseline (tsukuyomi.ckpt) and for A/B checks of training checkpoints.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File export_and_test.ps1 -Checkpoint <path.ckpt> -Name <folder name>
# Output:
#   train\ab\<Name>\*.wav + model.onnx + config.json

param(
    [Parameter(Mandatory = $true)][string]$Checkpoint,
    [string]$Name = "test"
)

$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $project ".venv\Scripts\python.exe"
$abDir = Join-Path $project ("train\ab\" + $Name)
$tsukuyomiConfig = Join-Path $project "train\tsukuyomi_config.json"

if (-not (Test-Path $Checkpoint)) { throw "checkpoint not found: $Checkpoint" }
New-Item -ItemType Directory -Force -Path $abDir | Out-Null

$env:PYTHONIOENCODING = "utf-8"
$env:CUDA_VISIBLE_DEVICES = ""   # export / inference on CPU

# 1) export checkpoint -> ONNX (FP16, EMA + stochastic, emb_lang unified automatically)
& $venvPython -m piper_train.export_onnx $Checkpoint (Join-Path $abDir "model.onnx")
if ($LASTEXITCODE -ne 0) { throw "export_onnx failed" }

$configSource = Join-Path $abDir "model.onnx.json"
if (-not (Test-Path $configSource)) { Copy-Item $tsukuyomiConfig (Join-Path $abDir "config.json") }
else { Copy-Item $configSource (Join-Path $abDir "config.json") }

# 2) synthesize the 6 fixed test sentences
$sentences = @(
    @{ lang = "zh"; text = "你好，我是大肥魚，今天也要吃白飯。" },
    @{ lang = "zh"; text = "早安，今天的天氣很好，我們一起出門吧。" },
    @{ lang = "zh"; text = "這個問題有點難，讓我想一下。" },
    @{ lang = "ja"; text = "こんにちは、大肥魚です。今日もご飯を食べます。" },
    @{ lang = "ja"; text = "おはよう、今日はいい天気ですね。" },
    @{ lang = "ja"; text = "その問題はちょっと難しいです。考えさせてください。" }
)

$index = 1
foreach ($s in $sentences) {
    $outName = "{0}_test{1}.wav" -f $Name, $index
    & $venvPython -m piper_train.infer_onnx `
        --model (Join-Path $abDir "model.onnx") `
        --config (Join-Path $abDir "config.json") `
        --output-dir $abDir `
        --output-filename $outName `
        --text $s.text `
        --language $s.lang `
        --speaker-id 0 `
        --noise-scale 0.5
    if ($LASTEXITCODE -ne 0) { throw ("inference failed: " + $s.text) }
    $index++
}

Write-Host "done: $abDir"
