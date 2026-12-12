"""由 v2 資料集建置 piper 訓練集（metadata.csv + wav\\）。

選句規則（2026-12-12 使用者指示：跳過人工複聽直接訓練）：
  - rainbow-fart 來源（file == "kugimiya-rainbow-fart"）：全部採用
    （來源包為人工切句、文字現成、程式量測無 BGM 跡象）
  - resegment 來源：採用映射標記為 ok 的句子；ng 與未標記一律排除（保守）
  - reject（無 id）一律排除
文字：mapping 的 text_effective（使用者修正稿）優先，否則 manifest 文字。

輸出：
  work\\dataset_raw\\metadata.csv   （id|text，無表頭）
  work\\dataset_raw\\wav\\<id>.wav  （自 work\\wav2 複製，唯讀來源不動）
  work\\dataset_raw\\selection.json （選句紀錄，供追溯）

用法：
  D:\\claudeFile\\20261212-piper-plus\\.venv\\Scripts\\python.exe scripts\\build_train_set.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
WAV2_DIR = PROJECT_DIR / "work" / "wav2"
MANIFEST = WAV2_DIR / "manifest.jsonl"
MAPPING = WAV2_DIR / "mapping.json"
OUT_DIR = PROJECT_DIR / "work" / "dataset_raw"

RF_SOURCE = "kugimiya-rainbow-fart"


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> int:
    reconfigure_stdout()
    if not MANIFEST.is_file():
        print(f"[錯誤] 找不到 {MANIFEST}")
        return 1
    mapping = json.loads(MAPPING.read_text(encoding="utf-8")) if MAPPING.is_file() else {}

    rows = [
        json.loads(line)
        for line in MANIFEST.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    wav_out = OUT_DIR / "wav"
    wav_out.mkdir(parents=True, exist_ok=True)

    selected: list[dict] = []
    stats = {"ok": 0, "rf": 0, "ng": 0, "unmarked": 0, "reject": 0, "missing_wav": 0}
    for row in rows:
        clip_id = row.get("id")
        if not clip_id:
            stats["reject"] += 1
            continue
        is_rf = row.get("file") == RF_SOURCE
        mark = (mapping.get(clip_id) or {}).get("mark")
        if is_rf:
            reason = "rf"
            stats["rf"] += 1
        elif mark == "ok":
            reason = "ok"
            stats["ok"] += 1
        elif mark == "ng":
            stats["ng"] += 1
            continue
        else:
            stats["unmarked"] += 1
            continue

        source_wav = WAV2_DIR / f"{clip_id}.wav"
        if not source_wav.is_file():
            stats["missing_wav"] += 1
            print(f"[警告] 找不到 WAV：{clip_id}")
            continue
        shutil.copy2(source_wav, wav_out / f"{clip_id}.wav")

        info = mapping.get(clip_id) or {}
        # 文字：使用者修正稿優先（僅 resegment 句有 mapping）
        text = info.get("text_effective") or row.get("text", "")
        selected.append(
            {"id": clip_id, "text": text, "duration_s": row["duration_s"], "reason": reason}
        )

    metadata = OUT_DIR / "metadata.csv"
    with metadata.open("w", encoding="utf-8", newline="") as handle:
        for item in selected:
            text = item["text"].replace("|", " ").strip()
            handle.write(f"{item['id']}|{text}\n")

    (OUT_DIR / "selection.json").write_text(
        json.dumps({"selected": selected, "stats": stats}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    total_dur = sum(item["duration_s"] for item in selected)
    durs = sorted(item["duration_s"] for item in selected)
    print(
        f"[選句] 共 {len(selected)} 句（ok {stats['ok']} + rf {stats['rf']}），"
        f"排除 ng {stats['ng']}、未標記 {stats['unmarked']}、reject {stats['reject']}、缺檔 {stats['missing_wav']}"
    )
    print(f"[時長] 總計 {total_dur / 60:.2f} 分鐘，min={durs[0]:.2f}s max={durs[-1]:.2f}s")
    print(f"[輸出] {metadata}")
    print(f"[目錄] {wav_out}（{len(list(wav_out.glob('*.wav')))} 檔）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
