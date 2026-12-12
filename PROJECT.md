# 20261212-piper-plus 專案計畫與環境紀錄

- 建立日期：2026-12-12
- 專案目的：以 `ayousanz/piper-plus-tsukuyomi-chan` 的 `releases/zs-v1/tsukuyomi.ckpt` 為起點，
  微調出 Live2D 角色「大肥魚」逐句配音（每句 20–60 字），中文與日文都要能講。
- 本文件為專案的常駐紀錄，環境異動、階段狀態與待辦事項異動時同步更新。

---

## 1. 專案資料夾結構

```text
D:\claudeFile\20261212-piper-plus\
├── voice\                 # 原始語料（唯讀：禁止刪除、修改、覆寫）
├── .venv\                 # 專案 Python 環境（見第 3 節）
├── scripts\               # 前處理、訓練、匯出腳本（.py / .ps1），尚未建立
├── work\                  # 所有處理產物，尚未建立
│   ├── raw_copy\          # 語料唯讀複本（原檔只讀，處理一律在這裡做）
│   ├── wav\               # 22050 Hz / mono / 16-bit，切句後
│   ├── aligned\           # 前處理完成資料集（config.json + dataset.jsonl）
│   └── logs\              # 訓練與前處理 log
├── baseline\              # 改版前基準 6 句測試音檔，尚未建立
├── checkpoints\           # 微調 checkpoint，尚未建立
├── ab\                    # A/B 試聽資料夾，尚未建立
├── export\                # ONNX + config.json 匯出，尚未建立
├── requirements.txt       # 依賴清單（目前為「規劃中、未安裝」）
├── .gitignore             # 忽略 .venv / voice / 訓練產物 / 大型二進位檔
├── PROJECT.md             # 本文件
└── *.md                   # 提示詞與規劃原始文件
```

> `work\` 以下皆為規劃中的目錄，會在階段二實際建立。
> 一切處理產物必須放在專案資料夾內的子目錄，不得寫入 `voice\`。

---

## 2. 硬體與作業系統（2026-12-12 實測）

| 項目 | 實測值 |
|---|---|
| 作業系統 | Windows 11，build `10.0.26300` |
| GPU | NVIDIA GeForce RTX 3050，8192 MiB，`sm_86` |
| 驅動 / CUDA | 驅動 621.40，CUDA UMD 13.5；**未安裝 CUDA Toolkit（無 nvcc，不影響 PyTorch）** |
| WSL2 | **未安裝**（無發行版）→ 走純 Windows 路線 |
| ffmpeg / sox / espeak-ng | **皆未安裝**（piper-plus 的英文 G2P 已不依賴 espeak-ng；音檔處理走 soundfile / librosa / PyAV） |
| 磁碟 | C: 剩 265.3 GB，D: 剩 208.1 GB |
| 訓練時 VRAM | 目前桌面應用（Chrome / VS Code / OpenCode）佔用約 2.1 GB，訓練前建議關閉，實際可用約 6 GB |
| 其他 | Git、git-lfs 已安裝；`uv` 未安裝（官方配方用 uv，改以 pip 等價安裝） |

---

## 3. Python 環境（專案內 `.venv`）

| 項目 | 值 |
|---|---|
| 環境路徑 | `D:\claudeFile\20261212-piper-plus\.venv` |
| 建立方式 | `C:\ProgramData\anaconda3\python.exe -m venv .venv`（Anaconda base） |
| Python 版本 | **3.12.7**（實際執行 `python --version` 確認） |
| pip 版本 | **26.3.1**（建立後升級，原始為 24.2） |
| 目前已安裝套件 | **僅 pip，無任何專案套件** |

啟用方式（PowerShell）：

```powershell
D:\claudeFile\20261212-piper-plus\.venv\Scripts\Activate.ps1
```

不啟用直接用完整路徑也可：

```powershell
D:\claudeFile\20261212-piper-plus\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**目前為空環境。** 依賴尚未安裝，原因見第 5 節：語料問題未解決前不先下載數 GB 套件。

---

## 4. 階段計畫與目前狀態

| 階段 | 內容 | 狀態 |
|---|---|---|
| 一 | 環境檢查、語料評估、計畫與時間預估 | **已完成（2026-12-12）**；環境可訓，語料判定不適用 |
| 二 | 環境套件安裝、基準音檔、前處理、品質篩選、逐字稿、切分 | 未開始（等待語料決定） |
| 三 | 微調訓練、checkpoint 監控、A/B 對照 | 未開始 |
| 四 | 最佳 checkpoint 匯出 ONNX、A/B 資料夾、結案報告 | 未開始 |

### 階段一已確認的結論

- 環境可行：RTX 3050 可用、CUDA 正常、磁碟充足、無 WSL2 也能走（上游 `monotonic_align` 已有 numba 後備實作，不需 MSVC 編譯；此點為閱讀上游原始碼的推論，**尚未在本機實測**）。
- 起點模型可取得：`tsukuyomi.ckpt`（319,079,115 bytes）、`config.json`、`tsukuyomi.onnx`（40,048,610 bytes），附 `SHA256SUMS` / `manifest.json` 可驗證。
- 起點訓練設定（官方 `training_recipe.json`）：`num_symbols=173`、`num_speakers=1`、`num_languages=6`、`batch_size=4`、`lr=2e-5` cosine、warmup 5、`lr_min=1e-5`、`ema_decay=0.9995`、`freeze_dp=true`、`precision=32-true`、500 epochs / 22,000 steps、語料 100 句。
- 語料判定不適用（詳見第 5 節）。

---

## 5. 待確認事項（目前阻斷點）

1. **語料不適用**：`voice\` 現有 4 個 `.m4a`（AAC 44100 Hz 立體聲，合計 18.1 分鐘），
   內容為第三方影片合輯：1 個歌曲 OP、2 個幾乎無間隙且 BGM 不斷（0% 靜音、能量動態僅約 8 dB）、
   1 個片段合輯（動態 38.8 dB、靜音 4.6%）。Silero VAD 判定語音約 11.3 分鐘，含唱歌誤判。
   扣除後可用的乾淨單人語料估計僅個位數分鐘，**遠低於 30 分鐘門檻**。
2. **目標音色描述未填**：是否為「釘宮理恵的聲線」、要偏移多少，尚未確認。
3. **逐字稿需下載模型**：本機無可用 Whisper 模型（`kotoba-whisper-v2.0-faster` 只有 refs 無實體），
   產初稿需下載約 1.5 GB，**未經使用者同意不下載**。
4. **授權風險**：語料為第三方影片轉錄的真實在世聲優聲音，授權不明。建議僅本機私用、成品不對外發布。

---

## 6. 訓練與匯出指令規劃（尚未驗證）

> 以下指令來源：Hugging Face `ayousanz/piper-plus-base` 與 `ayousanz/piper-plus-tsukuyomi-chan`
> 的 `releases/zs-v1/README.md`，以及 GitHub `ayutaz/piper-plus` tag `v2.0.0`
> 的 `src/python/piper_train/__main__.py`、`pyproject.toml`。
> **本專案尚未安裝套件，以下指令一律未執行、未驗證。**

```powershell
# 1) 安裝（會下載約 3–5 GB，含 torch 2.11.0+cu128）
D:\claudeFile\20261212-piper-plus\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 前處理（LJSpeech 格式 raw 資料夾）
python -m piper_train.preprocess --input-dir work\raw_copy --output-dir work\prepared `
  --dataset-format ljspeech --language ja-en-zh-es-fr-pt --sample-rate 22050 `
  --single-speaker --max-workers 1

# 3) 對齊到起點模型的音素／語言 ID
python releases\zs-v1\examples\prepare_single_speaker_finetune.py `
  --input-dir work\prepared --base-config releases\zs-v1\config.json --output-dir work\aligned

# 4) 微調（本專案的關鍵差異，見下方說明）
python -m piper_train --dataset-dir work\aligned `
  --resume_from_checkpoint releases\zs-v1\tsukuyomi.ckpt `
  --default_root_dir work\ft --accelerator gpu --devices 1 `
  --precision 16-mixed --batch-size 4 --num-workers 0 `
  --no-wavlm --no-compile --freeze-dp `
  --base_lr 1e-5 --disable_auto_lr_scaling `
  --lr-scheduler cosine --lr-warmup-epochs 5 --lr-min 1e-5 `
  --ema-decay 0.9995 --gradient-clip-val 1.0 `
  --max-epochs 100 --checkpoint-epochs 5 --save-top-k 3 `
  --val-every-n-epochs 1 --validation-split 0.1 --num-test-examples 6
```

**與官方範例的差異（必須注意）：**

- 官方範例用 `--resume-from-multispeaker-checkpoint`，該參數在原始碼中有
  `assert num_speakers == 1`，語意是「多說話人 → 單說話人」。
  本專案的 `tsukuyomi.ckpt` 本身是**單說話人**起點，正確作法是 `--resume_from_checkpoint`：
  腳本會因缺少 optimizer 狀態而自動退化為 weights-only 載入，並警告 epoch 從 0 開始。
- `--precision` 可選 `32-true` / `16-mixed` / `bf16-mixed`（上游預設 `bf16-mixed`）。
  起點模型是 `32-true` 訓練的；8 GB VRAM 下改用 mixed precision 是 OOM 取捨，需接受微小數值差異。
- `--save-top-k` 上游預設 `-1`（全部保留），checkpoint 含 optimizer 狀態、單顆可能 0.8–1.5 GB，
  本專案固定為 `3` 並每 5 epochs 存一次，避免吃滿磁碟。
- 匯出 ONNX 需在 **CPU** 執行（`CUDA_VISIBLE_DEVICES=-1`），GPU 存的 checkpoint 直接匯出會失敗。

---

## 7. 規範（不可違反）

1. `voice\` 內檔案僅供讀取，禁止刪除、修改、覆寫；所有處理在 `work\` 內以複本進行。
2. 語料與模型僅供私人使用，不上傳任何公開平台。
3. 二次微調使用保守學習率（起點 `1e-5` ~ `2e-5`），每次調整超參數需寫明理由。
4. 訓練封裝成獨立腳本並輸出 log，提供中斷續訓指令。
5. 每進入下一個耗時階段前，先回報並取得同意。
6. 若公開使用生成音訊，須標註 credit `Piper Plus:つくよみちゃん`；若改用其他聲優語料，需在結案報告標示該語料的授權限制。

---

## 8. 版本與變更紀錄

| 日期 | 變更 |
|---|---|
| 2026-12-12 | 建立專案 `.venv`（Python 3.12.7，由 Anaconda base `C:\ProgramData\anaconda3\python.exe -m venv` 建立） |
| 2026-12-12 | venv 內 pip 由 24.2 升級至 26.3.1 |
| 2026-12-12 | 完成階段一環境檢查與語料評估，產出本文件 |
| 2026-12-12 | `requirements.txt` 依上游 `v2.0.0` pyproject 與 PyPI `piper-plus==2.0.0` 寫入「規劃中依賴」，**尚未安裝** |
| 2026-12-12 | 新增 `.gitignore`（忽略 `.venv\`、`voice\`、`work\`、checkpoint/ONNX/WAV 等大型產物與 `.env`） |
