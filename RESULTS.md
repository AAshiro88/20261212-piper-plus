# 大肥魚語音專案 — 至今結果總結（2026-12-12）

> 目標：把 piper-plus「つくよみちゃん」模型微調成釘宮理恵聲線，供大肥魚 Live2D 頁面配音（中日雙語、私人使用）。
> 本文件彙整當天所有實驗結果與結論；細節過程見 `PROJECT.md`（逐步記錄）與 `TRAINING_REPORT.md`（訓練細節）。

---

## 1. 結論速覽（使用者實聽判定）

| 用途 | 目前最佳 | 音檔/模型位置 |
|---|---|---|
| **日文 TTS（最像釘宮）** | 二次訓練 epoch 199 | `train\ab\base_epoch199\model.onnx`（38.2MB FP16） |
| **日文固定台詞（真錄音）** | 零樣本-參考B 聲紋 / rainbow-fart 錄音 | `train\app_voicepack\`（60 句真錄音，3MB） |
| **中文 TTS** | 原版 tsukuyomi（自訓模型中文有雜音，待修） | `train\ab\baseline_tsukuyomi\model.onnx` |
| 中日固定台詞（原版聲線） | 原版 tsukuyomi | 同上 |

---

## 2. 語料

| 來源 | 句數 | 時長 | 備註 |
|---|---|---|---|
| YouTube 合集 4 檔（`voice\` 只讀） | v1 切句 235 → v2 重切 134（寫出 129） | 約 10.9 分鐘 | whisper large-v3 逐字稿；使用者 v1 標記 200 句（ok 約 112 句映射可用） |
| kugimiya-rainbow-fart（`D:\claudeFile\kugimiya-rainbow-fart`） | 60 | 2.96 分鐘 | 人工切句＋人工台詞（檔名即日文稿），192kbps MP3，量測無 BGM 跡象 |
| **訓練集（合計）** | **170 句** | **12.51 分鐘** | ok 112 ＋ rf 58；排除 ng 9、未標記 8、reject 7 |

語料根本限制：**混合多個角色音色**（露易絲/夏娜/大河等），訓練結果會偏向「多聲音的平均」，這是「完全不像」的主因之一，已與使用者確認「不分角色，像釘宮就好」。

---

## 3. 實驗紀錄與結果

### 3.1 第一次訓練（起點 tsukuyomi.ckpt）— 判定失敗

- 配置：LR 2e-5、batch 4→8、fp16、**無 WavLM**、無凍結 DP、500 epochs
- 結果：**「聲音完全不像、機械音重，僅 epoch 099 較乾淨」**（使用者實聽）
- 教訓：雙重微調（base→tsukuyomi→我們）放大雜訊；DP 未凍結；關 WavLM 犧牲音質；小語料 500 epochs 過擬合（199+ 機械音變重，甜點區在 ~100）

### 3.2 零樣本克隆（免訓練）— 日文可用、中文不行

- 作法：zs-v1 base + CAM++ 聲紋（3 種參考音：氣勢/中性/輕柔），直接合成
- 結果：**參考B（中性）日文「比較正常」；中文崩**。官方文件明載 base「未知說話者轉寫不完全」，日文參考聲紋套中文音素即散
- 附加價值：免訓練、每句合成約 1 秒、換參考音即換聲紋

### 3.3 第二次訓練（起點 zs-v1 base.ckpt）— 部分成功

- 配置：照上游做 tsukuyomi 的配方——多說話者→單說話者轉移（自動凍結 DP）、**WavLM 開啟**、LR 2e-5、batch 4、fp16、500 epochs、VRAM 5.2–6/8GB、耗時約 3.3 小時
- 結果（使用者實聽）：**epoch 199 日文最像釘宮**；中文有雜音（待查：疑似匯出時 emb_lang 統一把日文向量複製給中文）
- 追加實驗（已完成匯出）：`--no-unify-emb-lang` 版 epoch 199（`base_epoch199_nounify\`）與 epoch 499 已加入試聽頁，待使用者判定雜音是否消失

---

## 4. A/B 試聽集（同 6 句：中文×3＋日文×3）

`train\ab\` 下 16 個版本全部有 ONNX＋6 句 WAV，試聽頁 `http://127.0.0.1:8765/ab_review.html`：

| 分組 | 版本 |
|---|---|
| 基準 | 原版 tsukuyomi |
| 零樣本 | 參考A（氣勢）/ B（中性）/ C（輕柔） |
| 二次訓練 | 049 / 099 / 149 / 199 / 199（未統一）/ 299 / 399 / 499 |
| 一次訓練（對照用） | 024 / 099 / 199 / 299 / 499 |

---

## 5. 大肥魚 Live2D 頁面整合（muse-app-collection）

頁面語音架構：piper-plus ONNX（38MB FP16、173 音素、單說話者）＋ onnxruntime-web + 輕量 G2P，同源打包、按需載入。

| 路線 | 相容性 | 說明 |
|---|---|---|
| A. 錄音片段庫（rainbow-fart 60 句） | ✅ 已打包 | `train\app_voicepack\`：`rf_NN.mp3` ×60（ASCII 檔名）＋`lines.json`（日文台詞＋中文翻譯）。`say` 台詞比對到就播真錄音，否則退 TTS；可綁情緒套餐。約 3MB |
| B. 換 TTS 模型 | ✅ 規格相同 | `base_epoch199\model.onnx` 直接替換頁面的 `tsukuyomi.onnx`；日文即刻變成「最像」的版本 |

注意事項：頁面為同源打包零外部請求——兩者都要跟著打包；真人錄音授權不明，**頁面公開分享時語音包必須移除**；つくよみちゃん credit 依規則保留。

---

## 6. 踩坑記錄（影響後人的）

| 坑 | 解法 |
|---|---|
| PS 5.1 `$ErrorActionPreference=Stop` 會把 native stderr 警告當終止錯誤殺訓練 | 訓練腳本改 Continue |
| `--save-top-k N`（N>0）需 monitor 指標，Lightning 直接拒絕 | 用預設 -1 全存 |
| bf16-mixed 首次 validation 撞 cuFFT 不支援 BFloat16 STFT | 改 16-mixed |
| PS `*>>` 重導向 log 是 UTF-16LE、Add-Content header 是 ANSI，同一檔混合編碼 | 進度工具雙編碼解碼；epoch 以 batch-info 行數換算（tqdm 行被 stderr 緩衝，中途不可見） |
| Windows 空字串環境變數會被 PowerShell 刪除 | `CUDA_VISIBLE_DEVICES=""` 無效，須設 `-1`（否則 ONNX 匯出權重回 cuda:0 撞 device 不一致） |
| NVCF 支援日文的模型只有 gRPC；HTTP 全 500 | `nvidia-riva-client` gRPC 客戶端 |
| prepare_single_speaker_finetune.py 不處理 v2.0.0 寫的 `language_id: null` | 本地副本修：null 視同 0 |

---

## 7. 產物索引

| 內容 | 位置 |
|---|---|
| v2 切句資料集 | `work\wav2\`（187 句 manifest＋mapping） |
| 訓練集 | `work\dataset_raw\`（metadata.csv）、`work\dataset_prep\`（音素化）、`work\dataset_ft\`（173 音素對齊） |
| NV 重辨 | `work\asr\nv_whisper.jsonl`；邊界檢查 `work\asr\boundary_check.json` |
| 起點模型 | `train\tsukuyomi.ckpt`、`train\zs\{base.ckpt,base.onnx,campplus.onnx,config.json}` |
| 訓練腳本 | `train\run_train.ps1`（嘗試一）、`train\run_train_base.ps1`（嘗試二）、`train\progress.bat`（即時進度） |
| Checkpoint | `train\output\checkpoints\`（一次訓練 21 個）、`train\output_base\checkpoints\`（二次訓練） |
| A/B 試聽 | `train\ab\`（16 版本）＋試聽頁 `ab_review.html` |
| Live2D 語音包 | `train\app_voicepack\`（60 句錄音＋lines.json） |
| 報告 | `TRAINING_REPORT.md`（訓練細節）、本文件 |

---

## 8. 下一步（依優先序）

1. **修中文雜音**：`--no-unify-emb-lang` 匯出 epoch 199 對照 → 若無效試 149/249、`--no-fp16`
2. **若中文始終不行**：頁面採混合交付——日文用二次訓練模型、中文用原版 tsukuyomi（聲線不一致是已知取捨）
3. **根本解**：收單一角色 30 分鐘語料（需使用者指定角色），重跑整條管線（腳本全部現成）
4. Live2D 頁面整合：語音包＋模型替換交由頁面端實作（架構文件已具備全部知識）

---

## 9. 授權警告（隨時適用）

- 語料含第三方聲優（釘宮理恵）之聲音：**僅限本機私人使用，嚴禁上傳/分享語料、模型或合成音訊**
- rainbow-fart 60 句真錄音授權不明：頁面公開時**必須移除** `app_voicepack`
- 模型血統含 つくよみちゃん：公開使用生成音訊須標 credit「Piper Plus:つくよみちゃん」
- piper-plus 程式與底模：MIT
