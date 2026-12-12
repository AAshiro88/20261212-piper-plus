# 微調訓練報告（2026-12-12）

## 概要

| 項目 | 內容 |
|---|---|
| 目標 | 以 `ayousanz/piper-plus-tsukuyomi-chan`（tsukuyomi.ckpt）為起點，微調成釘宮理恵聲線（私人使用） |
| 起點模型 | `releases/zs-v1/tsukuyomi.ckpt`（weights-only，無 optimizer 狀態）+ config（173 音素、6 語言、22050Hz、medium） |
| 語料 | **170 句 / 12.51 分鐘**：v2 重切句（使用者 v1 標記 ok 映射而來）112 句 + rainbow-fart 58 句 |
| 訓練 | 500 epochs 正常跑完，實際耗時約 **1 小時 33 分**（13:47–15:20，RTX 3050 8GB、fp16、batch 8） |
| 產出 | 21 個 checkpoint（`train\output\checkpoints\`，epoch 24 起每 25 epoch 一個 + last） |

## 訓練集組成與未複聽風險（重要）

使用者指示跳過人工複聽直接訓練。選句規則：v2 映射 ok（112 句）+ rainbow-fart 全採（58 句）；
排除 ng 9、未標記 8、reject 7（見 `work\dataset_raw\selection.json`）。

已知風險：①部分文字殘留 whisper 聽寫錯誤（2 句已由使用者修正）；②合併句邊界未複聽；
③rainbow-fart 有 5 句被量測標記「動態平坦」（可能為氣聲台詞而非 BGM）。若成品有零星發音錯誤，
需回頭清理語料重訓，屬預期內的迭代成本。

## 超參數（與理由）

| 參數 | 值 | 理由 |
|---|---|---|
| base_lr | 2e-5（disable_auto_lr_scaling） | 規格書要求保守 1e-5–2e-5，採上游 Template B 值 |
| batch-size | 8 | Template B 為 4；實測 batch 4 時 VRAM 2.7GB/8GB、GPU 利用率僅 41%，升 8 後 4.0GB、74% |
| no-wavlm | 是 | WavLM 判別器需額外 1–2GB，8GB 卡不適用（上游指南對 ≤16GB 的建議） |
| precision | 16-mixed | bf16-mixed 在首次 validation 撞 cuFFT 不支援 BF16 STFT；上游指南對非 Ada 顯卡建議 16-mixed |
| max_epochs | 500 | 與起點模型自身微調輪數相同 |
| checkpoint-epochs | 25 | 每 25 epoch 存一個供 A/B 與回退（規格書 A/B 監控要求） |
| validation-split | 0.1 | 規格書 90/10 切分 |
| 其餘 | prosody-dim 16、ema-decay 0.9995、max-phoneme-ids 400、seed 1234 | 上游 Template B 預設 |

## A/B 試聽（改版前後同 6 句）

`train\ab\` 下每個資料夾含 `model.onnx`（38.2MB FP16）+ `config.json` + 6 句 wav（test1–3 中文、test4–6 日文）：

- `baseline_tsukuyomi\`：改版前基準（原 tsukuyomi 聲線）
- `epoch024\`、`epoch099\`、`epoch199\`、`epoch299\`、`epoch499\`：改版後，訓練越久音色越往語料偏移

聽的判斷點：①音色像不像釘宮理恵；②中文可懂度（有無明顯惡化）；③有無電音／破音；
④與基準相比日文自然度。**發現中文明顯惡化或音色崩壞時，選較早的 epoch 即可，不用硬撐到 499。**

## 待使用者試聽後的最終交付

- 選定 checkpoint 後：複製該資料夾的 `model.onnx` + `config.json` 為最終成品（epoch499 的已就緒）
- 其他 epoch 想聽：`powershell -File train\export_and_test.ps1 -Checkpoint <ckpt 路徑> -Name <名稱>`
- 或批次跑 `train\run_ab.bat`（編輯內 checkpoint 清單）

## 續訓／重訓指令

```powershell
# 從中斷的 checkpoint 續訓（optimizer 狀態會被載入）
powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -Resume "train\output\checkpoints\last.ckpt"

# 語料清理後重訓：重跑 build_train_set.py → preprocess → prepare_single_speaker_finetune.py → run_train.ps1
#   （dataset_prep / dataset_ft 資料夾需先手動刪除，prepare_single_speaker_finetune.py 不覆蓋既有輸出）
```

## 殘留問題

1. 訓練後段 log 有生成音訊 min/max 超出 ±1 的記錄（VITS 常見）；推論建議 `--noise-scale 0.5`（WavLM 系模型建議值，但本次訓練停用 WavLM 判別器，若輸出偶有爆音可降 noise-scale 或 c-wavlm 重訓）
2. validation loss 趨勢未分析（TensorBoard log 在 `train\output\lightning_logs\`）；本輪以人耳 A/B 為準
3. 語料文字品質未經全面人工校對（見上）

## 授權提醒

- **嚴禁**將語料、checkpoint 或合成音訊上傳公開平台；僅限本機私人使用
- 模型血統含「つくよみちゃん」（Piper Plus），公開使用生成音訊須標註 credit「Piper Plus:つくよみちゃん」——本專案目前僅私人使用，不受影響
- 語料含第三方聲優（釘宮理恵）之聲音（YouTube 轉錄與音樂平台合集），授權不明，成品不得對外發布
