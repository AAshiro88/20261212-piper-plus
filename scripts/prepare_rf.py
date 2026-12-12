"""把 kugimiya-rainbow-fart 語音包併入 v2 資料集（f05 來源）。

來源：D:\\claudeFile\\kugimiya-rainbow-fart\\voices\\*.mp3（唯讀，不修改來源專案）
該包已由作者人工切句並附台詞（檔名＝日文台詞，resource.csv 另有日中對照），
因此本腳本不做 ASR、不重切，只做：
  1. PyAV 解碼為 22050 Hz 單聲道 float32
  2. 峰值正規化到 -0.45 dBFS（與 prepare_audio 相同）
  3. 量測與 judge（沿用 prepare_audio 的門檻）
  4. 輸出 work\\wav2\\f05_nXXXX.wav，並「追加」到 work\\wav2\\manifest.jsonl
     （file 欄統一記為來源包名，另以 source_clip 記錄原 MP3 檔名）

已存在同 id 的 WAV 時整批跳過，可安全重跑。

用法：
  C:\\Users\\ayore\\.conda\\envs\\whisper-subs\\python.exe scripts\\prepare_rf.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from prepare_audio import PEAK_TARGET, TARGET_RATE, decode_mono, judge, measure, write_wav

PROJECT_DIR = Path(__file__).resolve().parents[1]
RF_VOICES = Path(r"D:\claudeFile\kugimiya-rainbow-fart\voices")
WAV_DIR = PROJECT_DIR / "work" / "wav2"
MANIFEST_PATH = WAV_DIR / "manifest.jsonl"
SOURCE_NAME = "kugimiya-rainbow-fart"


def reconfigure_stdout() -> None:
    """Windows 主控台預設 cp950，強制 UTF-8 避免亂碼。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def text_from_stem(stem: str) -> str:
    """檔名格式為「NN-台詞」，取第一個 ASCII 連字號後的台詞部分。"""
    index, sep, rest = stem.partition("-")
    if sep and index.isdigit() and rest:
        return rest
    return stem


def existing_ids() -> set[str]:
    """讀取 manifest 內已有的 id，供續跑判斷。"""
    if not MANIFEST_PATH.is_file():
        return set()
    ids: set[str] = set()
    for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("id"):
                ids.add(row["id"])
    return ids


def main() -> int:
    reconfigure_stdout()
    if not RF_VOICES.is_dir():
        print(f"[錯誤] 找不到來源目錄：{RF_VOICES}")
        return 1

    files = sorted(RF_VOICES.glob("*.mp3"))
    if not files:
        print(f"[錯誤] {RF_VOICES} 內沒有 MP3")
        return 1

    done = existing_ids()
    todo = [
        (index, path)
        for index, path in enumerate(files, 1)
        if f"f05_n{index:04d}" not in done
    ]
    if not todo:
        print(f"[略過] f05 共 {len(files)} 句已在 manifest 中，無事可做")
        return 0

    counts = {"pass": 0, "flag": 0, "reject": 0}
    kept_speech = 0.0

    with MANIFEST_PATH.open("a", encoding="utf-8") as manifest:
        for index, path in todo:
            clip_id = f"f05_n{index:04d}"
            out_path = WAV_DIR / f"{clip_id}.wav"
            try:
                audio = decode_mono(path)
            except Exception as error:  # noqa: BLE001 - 單檔解碼失敗不中斷整批
                print(f"[錯誤] 解碼失敗 {path.name}: {error}")
                manifest.write(
                    json.dumps(
                        {
                            "id": None,
                            "status": "reject",
                            "reasons": [f"解碼失敗 {type(error).__name__}"],
                            "file": SOURCE_NAME,
                            "source_clip": path.name,
                            "start": 0.0,
                            "end": 0.0,
                            "duration_s": 0.0,
                            "text": text_from_stem(path.stem),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                counts["reject"] += 1
                continue

            duration = round(len(audio) / TARGET_RATE, 3)
            metrics = measure(audio)
            status, reasons = judge(metrics, {}, duration)
            counts[status] += 1

            record = {
                "file": SOURCE_NAME,
                "source_clip": path.name,
                "start": 0.0,
                "end": duration,
                "duration_s": duration,
                "text": text_from_stem(path.stem),
                "avg_logprob": None,
                "no_speech_prob": None,
                **metrics,
            }
            if status == "reject":
                record.update({"id": None, "status": status, "reasons": reasons})
                manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(f"[reject] {clip_id} {duration:.2f}s {'、'.join(reasons)}")
                continue

            peak_linear = 10 ** (metrics["peak_dbfs"] / 20)
            gain = PEAK_TARGET / max(peak_linear, 1e-6)
            write_wav(out_path, audio * gain)
            kept_speech += duration
            record.update(
                {
                    "id": clip_id,
                    "status": status,
                    "reasons": reasons,
                    "gain_db": round(20.0 * math.log10(max(gain, 1e-6)), 2),
                }
            )
            manifest.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(
        f"\n[匯總] f05 新增 pass={counts['pass']} flag={counts['flag']} reject={counts['reject']}，"
        f"保留 {kept_speech / 60:.2f} 分鐘"
    )
    print(f"[清單] {MANIFEST_PATH}（追加）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
