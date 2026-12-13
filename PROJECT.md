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
├── scripts\               # 已建立：transcribe_ja.py / prepare_audio.py / verify_copy.py
├── work\                  # 處理產物
│   ├── raw_copy\          # ✅ 語料唯讀複本（SHA256 已驗證）
│   ├── transcript\        # ✅ 日文逐字稿 JSON / TXT / summary.json
│   ├── wav\               # ✅ 22050 Hz / mono / 16-bit 切句 + manifest.jsonl
│   ├── aligned\           # （待建）前處理完成資料集（config.json + dataset.jsonl）
│   └── logs\              # （待建）訓練與前處理 log
├── baseline\              # 改版前基準 6 句測試音檔，尚未建立
├── checkpoints\           # 微調 checkpoint，尚未建立
├── ab\                    # A/B 試聽資料夾，尚未建立
├── export\                # ONNX + config.json 匯出，尚未建立
├── requirements.txt       # 依賴清單（目前為「規劃中、未安裝」）
├── .gitignore             # 忽略 .venv / voice / 訓練產物 / 大型二進位檔
├── PROJECT.md             # 本文件
└── *.md                   # 提示詞與規劃原始文件
```

> `aligned\`、`logs\`、`baseline\`、`checkpoints\`、`ab\`、`export\` 仍為規劃中的目錄，會在需要時建立。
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
| 二 | 語料複本、逐字稿、轉檔切句、品質篩選、基準音檔 | **進行中**：逐字稿與切句量測已完成，基準音檔與套件安裝待語料決定 |
| 三 | 微調訓練、checkpoint 監控、A/B 對照 | 未開始 |
| 四 | 最佳 checkpoint 匯出 ONNX、A/B 資料夾、結案報告 | 未開始 |

### 階段一已確認的結論

- 環境可行：RTX 3050 可用、CUDA 正常、磁碟充足、無 WSL2 也能走（上游 `monotonic_align` 已有 numba 後備實作，不需 MSVC 編譯；此點為閱讀上游原始碼的推論，**尚未在本機實測**）。
- 起點模型可取得：`tsukuyomi.ckpt`（319,079,115 bytes）、`config.json`、`tsukuyomi.onnx`（40,048,610 bytes），附 `SHA256SUMS` / `manifest.json` 可驗證。
- 起點訓練設定（官方 `training_recipe.json`）：`num_symbols=173`、`num_speakers=1`、`num_languages=6`、`batch_size=4`、`lr=2e-5` cosine、warmup 5、`lr_min=1e-5`、`ema_decay=0.9995`、`freeze_dp=true`、`precision=32-true`、500 epochs / 22,000 steps、語料 100 句。
- 語料判定不適用（詳見第 5 節）。

---

## 5. 目前狀態與待決策（2026-12-12 更新）

### 已由使用者確認

- **目標音色**：釘宮理恵的聲線。
- **授權範圍**：僅私人使用，不商用、成品不對外發布。
- **語料來源**：僅 `voice\` 內 4 個第三方影片轉錄的 `.m4a`（合計 18.1 分鐘），授權不明；
  使用者表示需要更多語料會再找。

### 階段二已完成的動作（全部唯讀處理，未安裝套件、未下載模型、未啟動訓練）

| 產物 | 內容 |
|---|---|
| `work\raw_copy\` | 4 檔副本，SHA256 與 `voice\` 原檔逐檔相符（`scripts\verify_copy.py` 驗證） |
| `work\transcript\` | 日文逐字稿：4 份 JSON（含 word 時間戳）+ TXT + `summary.json` |
| `work\wav\` | 235 個切句 WAV（22050 Hz / mono / 16-bit，峰值正規化 -0.45 dBFS）+ `manifest.jsonl` |
| `scripts\transcribe_ja.py` | 借用 `20261017-whisper-subs` 的 conda 環境與本機 large-v3 快取，離線執行 |
| `scripts\prepare_audio.py` | 重採樣、切句、正規化、品質量測與 pass/flag/reject 判定 |
| `scripts\verify_copy.py` | 原檔與副本的 SHA256 比對 |

> 不使用 whisper-subs 的 `transcribe.py`：其 `config.json` 固定啟用 OpenCC `s2twp`
> （會把日文漢字改寫成繁體，例：国→國），且 `initial_prompt` 為「繁體中文。」會干擾日文解碼。

### 量測結果

| 檔案 | 時長 | VAD 後語音 | 段數 | 1–10s 內 | 疑似非語音 >0.6 |
|---|---|---|---|---|---|
| 1 歌曲 OP | 90.1 s | 2.7 s | 1 | 1 | 0 |
| 2 15選 | 60.1 s | 52.2 s | 10 | 8 | 0 |
| 3 名言合輯 | 590.8 s | 513.2 s | 146 | 126 | 90 |
| 4 排行榜 | 346.0 s | 277.2 s | 78 | 68 | 53 |

切句篩選：**pass 33 句（1.93 分鐘）／flag 170 句（8.96 分鐘）／reject 32 句（3.20 分鐘）**。
flag 主因：能量過於平穩疑似 BGM 125 句、疑似非語音 143 句、原始溢位 27 句。

### 關鍵問題（阻斷訓練）

1. **pass 的 33 句多數不是釘宮理恵**：乾淨無 BGM 的段落正是旁白主持人
   （「こんにちは、典役JKのさくらです」「今日も声優ボイスを紹介していきたいと思います」等），
   屬於另一位說話人。
2. **釘宮理恵的台詞幾乎都帶 BGM／音效**：動畫台詞片段能量動態低（`energy_std_db < 6`），
   強行使用會把背景樂學進音色。
3. **可用語料遠低於 30 分鐘門檻**：真正「乾淨 + 正確說話人」的量需人工試聽才能確定，
   目前上界約 1.93 分鐘。

### 待決策

1. 是否繼續尋找更乾淨的釘宮理恵語料（朗讀、廣播、CD 特典等單人無 BGM 來源）。
2. 是否改用可自由使用的日文聲音來源，避開真實聲優聲音的授權風險。
3. 在語料未達標前，**不啟動微調訓練**（依專案規範第 2 條）。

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

## 8. GPT-SoVITS 候選方案（待測試）

- **目前狀態**：**待測試**（尚未安裝、尚未下載模型、尚未在本機驗證；待使用者有空再進行測試）。

### 來源

- 2026-12-13 於 Threads 看到 Sky（`@che_lantian`）分享 GitHub repo [`LanTianBS/muse-tts-setup`](https://github.com/LanTianBS/muse-tts-setup)（當天建立的公開 repo）。
- 定位：面向新手的 Windows GPT-SoVITS 部署教學，讓 Muse 透過 Tailscale Serve 呼叫本機語音合成服務。

### 方法摘要

- **零樣本克隆（免訓練）**：不進行模型訓練；準備一段 5–8 秒（接受 3–10 秒、單聲道 WAV）的參考錄音與對應逐字稿，直接以 GPT-SoVITS 預訓練模型做零樣本音色克隆。
- **服務與呼叫方式**：於 Windows 執行本機 API 服務，透過 Tailscale Serve 提供 HTTPS 端點；Muse 呼叫 `POST /tts` 取得回傳的 WAV 音檔，並以 Bearer token 驗證。
- **首次下載與建議配置**：
  - 首次需下載約 1.31 GB 基礎模型，另加 Python 與推理套件。
  - 建議系統：Windows 10/11、16 GB 以上記憶體；GPU 版建議 8 GB 以上 VRAM 且驅動支援 CUDA 13.2。
  - 磁碟預留空間：CPU 版約 6 GB、GPU 版約 15 GB。
- **作者實測推論耗時**（合成約 2.8–3.56 秒的日文句）：
  - GPU（RTX 4070 12 GB）：首次 2.48 秒、後續 0.71–0.95 秒。
  - CPU（i5-13600K）：首次 27.26 秒、後續 7.01–8.35 秒。
- **範例聲庫與授權提醒**：範例聲音採用つくよみちゃん語料；文件提醒原始聲庫與擷取片段原則上不得再散布，第三方使用須遵守署名與授權條款。

### 與本專案（piper-plus 微調）的比較結論

| 面向 | 本專案（piper-plus 微調） | GPT-SoVITS 候選方案 |
|---|---|---|
| 路線定位 | 訓練資產路線（170 句 / 12.51 分鐘語料微調，產出約 38 MB ONNX 進瀏覽器） | 免訓練零樣本服務路線（Windows 本機 API + Tailscale Serve） |
| 優勢 | Live2D 即時互動與嘴型同步、手機離線可用 | 上手快、換參考音即可換聲音，適合當試金石快速驗證中文克隆效果 |
| 代價／限制 | 換聲音須重訓、中文表現不滿意、零樣本中文不可用 | 綁定 Windows 電腦開機與服務運行；API 回傳音檔不適合 Live2D 即時對嘴；主聊天語音仍只能用系統內建聲音（此方案為生成音檔附在聊天中） |

- **結論**：兩條路線不衝突——Live2D 持續沿用 piper 路線，GPT-SoVITS 先用來快速驗證中文自然度與音色克隆表現。

### 待測試檢查清單（使用者有空再測，目前不安裝）

- [ ] **硬體與環境**：確認本機 RTX 3050 8 GB 是否能順利執行，以及驅動與 CUDA 版本是否符合要求。
- [ ] **磁碟空間**：確認首次下載基礎模型與推理套件的可用空間（GPU 版建議預留 15 GB）。
- [ ] **參考音合規**：參考錄音僅使用有權使用或私人範圍內的素材，不上傳、不散布。
- [ ] **推論速度量測**：日文與中文各以固定測試句合成，實測 GPU 單句合成秒數。
- [ ] **A/B 試聽比較**：與原版つくよみちゃん、`base_epoch199` 做 A/B 試聽，重點檢視中文自然度與音色相似度。
- [ ] **連線與金鑰管理**：確認 Tailscale 連通性與 Bearer token 保存方式（token 不寫入檔案或聊天紀錄）。
- [ ] **授權確認**：再次核對聲庫使用條款與署名規範。

### 判斷標準

- 若中文克隆表現**明顯優於** piper 現況，才考慮接成聊天語音生成路線；否則保留本紀錄，不再進一步投入。

---

## 9. 版本與變更紀錄

| 日期 | 變更 |
|---|---|
| 2026-12-12 | 建立專案 `.venv`（Python 3.12.7，由 Anaconda base `C:\ProgramData\anaconda3\python.exe -m venv` 建立） |
| 2026-12-12 | venv 內 pip 由 24.2 升級至 26.3.1 |
| 2026-12-12 | 完成階段一環境檢查與語料評估，產出本文件 |
| 2026-12-12 | `requirements.txt` 依上游 `v2.0.0` pyproject 與 PyPI `piper-plus==2.0.0` 寫入「規劃中依賴」，**尚未安裝** |
| 2026-12-12 | 新增 `.gitignore`（忽略 `.venv\`、`voice\`、`work\`、checkpoint/ONNX/WAV 等大型產物與 `.env`） |
| 2026-12-12 | 建立 `scripts\`、`work\raw_copy\`、`work\transcript\`，複製語料副本並以 SHA256 驗證 |
| 2026-12-12 | 以 whisper-subs 環境 + 本機 large-v3 離線完成日文逐字稿（未下載任何模型） |
| 2026-12-12 | 完成轉 22050 Hz 單聲道 16-bit、依逐字稿切句、峰值正規化與品質量測（235 句，pass 33 / flag 170 / reject 32） |
| 2026-12-12 | 試聽頁 `work\review\review.html` 加入文字即時修改（localStorage 存 `texts`，匯出一併輸出） |
| 2026-12-12 | `file://` 無法載入媒體（`net::ERR_FAILED`），改以本機 HTTP 伺服器 `127.0.0.1:8765` 提供 `work\` |
| 2026-12-12 | 使用者完成 v1 試聽標記：200/203 句、2 處文字修正，存於 `work\review\review_result.json` |
| 2026-12-12 | 新增 `scripts\resegment.py`：以 word 時間戳重切句子（v1 235 句 → v2 134 句），產物放 `work\wav2\`（保留 `work\wav\` 供對照） |
| 2026-12-12 | 修正重切分組上限未扣除邊界 padding，導致 25 句被誤判「過長 >10s」丟棄的問題（新增 `GROUP_MAX_DUR=9.4`） |
| 2026-12-12 | 重切後標記映射：v2 129 句中 ok 112 / ng 9 / 未標記 8，2 處文字修正已帶入 |
| 2026-12-12 | 專案 `.venv` 安裝 `nvidia-riva-client==2.29.0`（NVIDIA 官方、MIT）及其依賴 grpcio/protobuf/websockets，同步更新 `requirements.txt` |
| 2026-12-12 | 探測 NVCF 免費端點：支援日文的 whisper-large-v3 與 parakeet-1.1b-multilingual 僅提供 gRPC（HTTP 一律 500）；parakeet-tdt-0.6b 有 HTTP 但不支援日文；nemotron-asr-streaming 各參數組合皆被拒（type=online 未部署） |
| 2026-12-12 | 新增 `scripts\transcribe_nvcf.py`：以 gRPC（whisper-large-v3, ja-JP）重辨 129 句全數成功（67s），輸出 `work\asr\nv_whisper.jsonl`；該端點不回傳詞級時間戳 |
| 2026-12-12 | 品質比對：NV 文字與本機 whisper 僅 10 句相同；NV 有 64 句明顯較短、1 句「あああ…」重複幻覺，但部分句子（如 f03_n0016）明顯較佳 → 不自動採用，改於試聽頁並列由使用者逐句判斷 |
| 2026-12-12 | 新增 `scripts\check_boundaries.py`：能量起訖 vs 本機逐字稿 word 時間戳，產出 `work\asr\boundary_check.json`；門檻含「峰值 -15dB」上限修正，避免 BGM 均勻句被誤判完全靜音 |
| 2026-12-12 | 邊界檢查結果：句首有未對應文字的語音 13 句（最大 +3.99s）、句尾 11 句（最大 +6.40s）、句首多餘靜音 3 句、句尾多餘靜音 9 句、找不到字詞時間戳 7 句 |
| 2026-12-12 | 試聽頁 v3：顯示 NV 異文（119 句）與「採用 NV」按鈕、邊界檢查 ✂ 標記（39 句）、計數「NV 異文 N」；採用／還原功能已驗證不影響既有標記 |
| 2026-12-12 | 使用者提供 `D:\claudeFile\kugimiya-rainbow-fart`（VSCode 彩虹屁語音包，來源為網易雲合集 id=426850381）；評估：60 檔 MP3 192kbps/44.1kHz 共 2.96 分鐘，檔名即日文台詞＋resource.csv 日中對照（人工整理稿），抽 4 檔以本機 large-v3 驗證四抽四中，能量動態 17–41dB 無 BGM 跡象、無溢位，時長 0.6–6.2s 全在訓練區間 |
| 2026-12-12 | 使用者同意併入。新增 `scripts\prepare_rf.py`：MP3 → 22050Hz 單聲道 → 峰值正規化 → 量測 → 追加 manifest（來源包人工切句，不做 ASR 不重切）；產出 `f05_n0001–n0060`，58 句 2.94 分鐘，2 句過短（<1s）reject |
| 2026-12-12 | `check_boundaries.py` 與 `transcribe_nvcf.py` 加防呆：僅處理 resegment（mapping 有登記）的句子，f05 人工稿來源略過 |
| 2026-12-12 | 試聽頁更新為 187 句：f05 區塊 58 句，flag 為資訊性提示（來源母帶峰值較熱、5 句動態平坦疑似氣聲台詞而非 BGM），實際可用性由使用者試聽判定 |
| 2026-12-12 | **使用者決定跳過人工複聽直接開訓**（「我好懶得聽，你直接訓練好了」）。訓練集組成：v2 映射 ok 112 句 + rainbow-fart 58 句 = **170 句 / 12.51 分鐘**；排除 ng 9、未標記 8、reject 7。風險已告知：文字殘留 whisper 錯字、合併句邊界未複聽，成品可能有零星發音錯誤，先訓後聽再迭代 |
| 2026-12-12 | 關閉試聽伺服器（port 8765 PID 17328）並刪除暫存啟動腳本 |
| 2026-12-12 | 安裝訓練依賴成功（torch 2.11.0+cu128、pytorch-lightning 2.6.6、piper-train 2.0.0 wheel、pyopenjtalk-plus 0.4.1.post10 等，全數裝入 `.venv`）；CUDA 可用、RTX 3050 capability (8,6)、monotonic_align 可 import |
| 2026-12-12 | 下載起點模型 `train\tsukuyomi.ckpt`（319MB，weights-only 無 optimizer 狀態）+ `tsukuyomi_config.json`（173 音素、multilingual、6 語言、num_speakers=1、22050Hz） |
| 2026-12-12 | 新增 `scripts\build_train_set.py`：依標記選句、複製 WAV、產 `work\dataset_raw\metadata.csv`（id｜text）+ selection.json 追溯檔 |
| 2026-12-12 | 前處理：`piper_train.preprocess --language ja`（pyopenjtalk 65 音素 + 能量 VAD）170/170 成功 → `work\dataset_prep` |
| 2026-12-12 | 音素對齊：抓官方 `train\prepare_single_speaker_finetune.py`（master 版，v2.0.0 tag 無此檔），修一處 v2.0.0 前處理寫 `language_id: null` 未被處理的問題（null 視同 0=ja），對齊到 173 音素 → `work\dataset_ft`（170 句） |
| 2026-12-12 | 新增 `train\run_train.ps1`（獨立訓練腳本 + log + 續訓參數）與 `train\export_and_test.ps1`（匯出 ONNX + 合成 6 句固定測試句，句子放 UTF-8 `test_sentences.json` 避免 PS5.1 無 BOM 亂碼） |
| 2026-12-12 | 改版前基準完成：`train\ab\baseline_tsukuyomi\`（ONNX 38.2MB FP16 + 6 句 wav，zh 用 language_id=2、ja 用 0，noise-scale 0.5） |
| 2026-12-12 | 訓練踩坑記錄：①PS5.1 `$ErrorActionPreference=Stop` 會把 python stderr 的無害警告（triton not found）當終止錯誤殺掉訓練 → 改 Continue；②`--save-top-k 3` 需配 monitor 指標， Lightning 直接拒絕 → 移除（預設 -1 全存）；③`bf16-mixed` 在第一次 validation 撞 `cuFFT doesn't support BFloat16` → 改 `16-mixed`（上游指南對非 Ada 顯卡的建議值） |
| 2026-12-12 | 訓練超參數定案（理由見 run_train.ps1 表頭）：`--max_epochs 500 --batch-size 4 --samples-per-speaker 4 --checkpoint-epochs 25 --no-wavlm --base_lr 2e-5 --disable_auto_lr_scaling --ema-decay 0.9995 --max-phoneme-ids 400 --val-every-n-epochs 25 --seed 1234 --validation-split 0.1`，resume_from_checkpoint=tsukuyomi.ckpt（weights-only → strict=False 載入、epoch 從 0 起算） |
| 2026-12-12 | 量測 batch 4 時 VRAM 僅 2.7GB、GPU 利用率 41%（GPU 餵不飽），調升為 `--batch-size 8 --num-workers 4` 後 VRAM 4.0GB、利用率 74%，epoch 時間約 1.7 分鐘（後段更快） |
| 2026-12-12 | **訓練正常跑完 500 epochs（exit 0）**，產出 21 個 checkpoint（epoch 24 起每 25 epoch 一個 + last.ckpt，共 19.7GB，位於 `train\output\checkpoints\`）；訓練後段 log 有生成音訊 min/max 超出 ±1 的記錄（VITS 常見，推論時 noise-scale 0.5 可緩解） |
| 2026-12-12 | 產生 A/B 試聽集：`train\ab\` 下 baseline_tsukuyomi（改版前）+ epoch024 / epoch099 / epoch199 / epoch299 / epoch499（改版後），每個資料夾含 ONNX、config 與同 6 句測試 wav |
| 2026-12-12 | A/B 匯出踩坑：`CUDA_VISIBLE_DEVICES=""` 在 Windows/PowerShell 會刪除變數（Win32 無空值環境變數），GPU 未被隱藏導致 load_from_checkpoint 權重回 cuda:0、ONNX trace 撞 cpu/cuda 不一致 → 改設 `-1` |
| 2026-12-12 | A/B 匯出全數完成；新增 `train\TRAINING_REPORT.md`（語料、超參數、A/B 說明、續訓指令、殘留問題、授權提醒）。**待使用者試聽選定最佳 epoch 後交付最終 ONNX**（epoch499 的 ONNX 已就緒於 `train\ab\epoch499\model.onnx`） |
| 2026-12-12 | **使用者試聽判定：微調結果「聲音完全不像、機械音重，僅 epoch099 較乾淨」**；使用者提議從零訓練，經說明（12.5 分鐘從零訓練 VITS 不成語言）後改走兩步：①零樣本克隆實驗（免訓練）②若不足再從 zs-v1 base（非 tsukuyomi）重訓。診斷：語料混合多角色（露易絲/夏娜/大河等）導致音色平均化、雙重微調放大雜訊、小語料過擬合（199+ 機械音變重）、停用 WavLM 判別器犧牲感知品質 |
| 2026-12-12 | 使用者選定：目標＝「不分角色，像釘宮就好」；先跑零樣本。下載 zs-v1 bundle（`train\zs\`：base.onnx 40.7MB FP16、campplus.onnx 28.3MB、config.json），新增 `scripts\make_zs_samples.py`：以 CAM++ 從 3 個不同能量型參考音檔（f05_n0027 氣勢／f05_n0001 中性／f05_n0041 輕柔）抽取聲紋，合成 3 參考 × 6 句 = 18 句，輸出 `train\ab\zs_refA|B|C\` |
| 2026-12-12 | 試聽頁更新為 9 版本（原版＋零樣本×3＋微調×5），零樣本欄排於原版旁供直接對照 |
| 2026-12-12 | **二次訓練試聽判定：base_epoch199 日文最像釘宮；中文有雜音（原因待查，疑似 emb_lang 統一或 fp16）**。新增即時訓練進度工具 `scripts\train_progress.py`＋`train\progress.bat`（處理 PS *>> UTF-16LE 混合編碼 log 的解析；epoch 以 batch-info 行數換算，tqdm 行被緩衝不可靠） |
| 2026-12-12 | 使用者提出將 rainbow-fart 語音包裝進大肥魚 Live2D 頁面（muse-app-collection）。結論：60 句錄音可作「固定語音台詞庫」（約 3MB、同源打包、需 ASCII 檔名），非 TTS 模型不能取代合成管線；`base_epoch199\model.onnx`（38.2MB FP16）與頁面 piper 規格相同可整顆替換。新增 `scripts\make_app_voicepack.py` → `train\app_voicepack\`（rf_NN.mp3 ×60＋lines.json 台詞對照＋README）；真人錄音授權不明，頁面公開時不可包含 |
| 2026-12-12 | 新增結果總結文件 `RESULTS.md`（全部實驗彙整版：語料、兩次訓練、零樣本、A/B、Live2D 整合、踩坑、產物索引、下一步）；PROJECT.md 保留為逐步操作紀錄 |
| 2026-12-12 | 二次訓練完整收尾（500/500 epochs、耗時約 3.3 小時）。匯出 `base_epoch499`（last.ckpt）與 `base_epoch199_nounify`（`--no-unify-emb-lang`，中文雜音實驗：讓中文沿用 base 原生語言向量）加入試聽頁，試聽頁共 17 版本 |
| 2026-12-12 | **零樣本試聽判定：參考B（中性）日文「比較正常」，中文不可用**；使用者結論「中日一起的話原版比較好」。診斷：官方文件明載 base「未知說話者轉寫不完全」，日文參考聲紋套到中文音素即崩 |
| 2026-12-12 | 第二次訓練（照上游 tsukuyomi 配方）：起點改 `train\zs\base.ckpt`（323,378,981 bytes 與官方記錄一致，多說話者→單說話者轉移、自動凍結 DP）、**WavLM 判別器開啟**（batch 4、VRAM 5.2/8GB）、LR 2e-5、500 epochs、checkpoint 每 25 存至 `train\output_base\`；驗證 tsukuyomi 與 base 的音素表完全一致，直接重用 `work\dataset_ft`。腳本 `train\run_train_base.ps1`、log `train\train_base.log`。當前交付策略：純日文用零樣本參考B，中日用原版，待本次訓練 A/B 結果再定 |
| 2026-12-13 | 新增第 8 節「GPT-SoVITS 候選方案（待測試）」：記錄 `LanTianBS/muse-tts-setup` 方法摘要、與 piper-plus 微調路線之比較結論、7 項待測試檢查清單與判斷標準（僅紀錄，尚未安裝或驗證）；原第 8 節「版本與變更紀錄」順移為第 9 節 |
