"""檢查 v2 切句邊界：語音能量起點/終點 vs 字詞時間戳。

目的：找出「聲音有、文字沒有」的句首句尾（whisper 漏字或時間戳漂移），
以及可自動裁掉的多餘靜音。只讀 work\\wav2、work\\transcript、work\\asr，
產物放 work\\asr\\，不動已切好的 WAV。

字詞時間戳來源：work\\transcript（本機 whisper large-v3，即當初切邊界的依據）。
NV 端點（transcribe_nvcf.py）不回傳詞級時間戳，故不採用。

判定（門檻 0.3 秒，字詞時間戳誤差常見 0.2–0.5 秒）：
  - 語音起點比第一個字早 >0.3s  → 句首有未對應文字的語音
  - 最後一個字比語音終點早 >0.3s → 句尾有未對應文字的語音
  - 語音起點 >0.5s               → 句首多餘靜音（可裁）
  - 語音終點距結尾 >0.5s         → 句尾多餘靜音（可裁）

輸出：work\\asr\\boundary_check.json

用法：
  D:\\claudeFile\\20261212-piper-plus\\.venv\\Scripts\\python.exe scripts\\check_boundaries.py
"""

from __future__ import annotations

import audioop
import json
import math
import sys
import wave
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
WAV_DIR = PROJECT_DIR / "work" / "wav2"
MANIFEST = WAV_DIR / "manifest.jsonl"
MAPPING_PATH = WAV_DIR / "mapping.json"
TRANSCRIPT_DIR = PROJECT_DIR / "work" / "transcript"
OUT_PATH = PROJECT_DIR / "work" / "asr" / "boundary_check.json"

# 參數（每次調整需在 PROJECT.md 記錄理由）
FRAME_MS = 10  # 能量分析框長
ONSET_MARGIN_MS = 300  # 語音與文字起點允許誤差
SILENCE_MS = 500  # 超過此靜音量即視為多餘靜音
MIN_LEVEL_DB = -45.0  # 絕對下限：低於此一律視為靜音
FLOOR_ABOVE_DB = 10.0  # 相對門檻：噪聲底 +10 dB
PEAK_BELOW_DB = 15.0  # 相對門檻：峰值 -15 dB（避免 BGM 句門檻高過峰值而誤判靜音）
RUN_FRAMES = 3  # 需連續 3 框（30ms）才算語音，避免單框雜訊


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_transcripts() -> dict[str, dict]:
    """回傳 {音檔主檔名: {(起, 迄): segment 資料}}（key 與音檔 stem 對應）。"""
    result: dict[str, dict] = {}
    for path in TRANSCRIPT_DIR.glob("*.json"):
        if path.stem == "summary":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        result[path.stem] = {
            (round(float(seg["start"]), 2), round(float(seg["end"]), 2)): seg
            for seg in data.get("segments", [])
        }
    return result


def load_v1_manifest() -> dict[str, dict]:
    """回傳 {v1 id: v1 列}，用來把 mapping 的 old_ids 對回逐字稿 segment。"""
    path = PROJECT_DIR / "work" / "wav" / "manifest.jsonl"
    result: dict[str, dict] = {}
    if not path.is_file():
        return result
    for row in load_jsonl(path):
        if row.get("id"):
            result[row["id"]] = row
    return result


def clip_words(row: dict, mapping: dict, transcripts: dict, v1_rows: dict) -> list[tuple[float, float]]:
    """回傳該句涵蓋的字詞 (相對起秒, 相對訖秒)，以本機逐字稿 word 時間戳為準。"""
    old_ids = (mapping.get(row["id"]) or {}).get("old_ids") or []
    by_span = transcripts.get(Path(row["file"]).stem, {})
    words: list[tuple[float, float]] = []
    for old_id in old_ids:
        v1 = v1_rows.get(old_id)
        if not v1:
            continue
        seg = by_span.get((round(float(v1["start"]), 2), round(float(v1["end"]), 2)))
        if not seg:
            continue
        for word in seg.get("words") or []:
            words.append((float(word["s"]) - row["start"], float(word["e"]) - row["start"]))
    if words:
        words.sort()
    return words


def energy_bounds(path: Path) -> tuple[int, int, int]:
    """回傳 (sample_rate, onset_ms, offset_ms)；判定為無語音時 onset > offset。"""
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        width = handle.getsampwidth()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"僅支援 16-bit：{path.name}")
    if channels > 1:
        frames = audioop.tomono(frames, 2, 0.5, 0.5)

    frame_samples = max(1, int(rate * FRAME_MS / 1000))
    frame_bytes = frame_samples * 2
    levels: list[float] = []
    for offset in range(0, len(frames), frame_bytes):
        chunk = frames[offset:offset + frame_bytes]
        if len(chunk) < 2:
            break
        rms = audioop.rms(chunk, 2)
        levels.append(20.0 * math.log10(max(rms, 1) / 32768.0))
    if not levels:
        return rate, 0, 0

    peak = max(levels)
    floor = sorted(levels)[int(len(levels) * 0.2)]
    # 門檻取「噪聲底+10dB」與「峰值-15dB」的較小者，再以絕對下限收斂，
    # 否則 BGM 均勻句的噪聲底接近峰值，門檻會高過峰值而誤判為完全靜音
    threshold = max(MIN_LEVEL_DB, min(floor + FLOOR_ABOVE_DB, peak - PEAK_BELOW_DB))

    def run_start(index: int) -> bool:
        end = min(index + RUN_FRAMES, len(levels))
        return all(levels[i] > threshold for i in range(index, end))

    def run_end(index: int) -> bool:
        start = max(0, index - RUN_FRAMES + 1)
        return all(levels[i] > threshold for i in range(start, index + 1))

    onset_frame = next((i for i in range(len(levels)) if run_start(i)), None)
    offset_frame = next((i for i in range(len(levels) - 1, -1, -1) if run_end(i)), None)
    if onset_frame is None or offset_frame is None:
        return rate, 0, -1
    return rate, onset_frame * FRAME_MS, (offset_frame + 1) * FRAME_MS


def main() -> int:
    reconfigure_stdout()
    if not MANIFEST.is_file():
        print(f"[錯誤] 找不到 {MANIFEST}")
        return 1

    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8")) if MAPPING_PATH.is_file() else {}
    if not mapping:
        print(f"[錯誤] 找不到或空的 {MAPPING_PATH}，無法對應重切來源")
        return 1
    v1_rows = load_v1_manifest()
    if not v1_rows:
        print(f"[錯誤] 找不到 v1 manifest，無法把 old_ids 對回逐字稿")
        return 1
    transcripts = load_transcripts()
    if not transcripts:
        print(f"[錯誤] {TRANSCRIPT_DIR} 內沒有逐字稿")
        return 1

    written = [row for row in load_jsonl(MANIFEST) if row.get("id")]
    print(f"[清單] {len(written)} 句待檢查")

    report: dict = {}
    counts: dict[str, int] = {}
    worst_lead: list[tuple[float, str]] = []
    worst_tail: list[tuple[float, str]] = []

    def bump(name: str) -> None:
        counts[name] = counts.get(name, 0) + 1

    for row in written:
        clip_id = row["id"]
        if clip_id not in mapping:
            # 非重切來源（如 f05 rainbow-fart，人工切句、文字現成），不適用本檢查
            bump("非重切來源，略過")
            continue
        path = WAV_DIR / f"{clip_id}.wav"
        if not path.is_file():
            continue
        _, onset_ms, offset_ms = energy_bounds(path)
        words = clip_words(row, mapping, transcripts, v1_rows)
        flags: list[str] = []
        dur_ms = int(row["duration_s"] * 1000)

        if offset_ms < 0:
            flags.append("無有效語音能量")
            bump("無有效語音能量")
        elif not words:
            flags.append("找不到字詞時間戳")
            bump("找不到字詞時間戳")
        else:
            first_word_ms = int(words[0][0] * 1000)
            last_word_ms = int(words[-1][1] * 1000)
            lead_gap = first_word_ms - onset_ms  # 正值 = 語音比文字早
            tail_gap = offset_ms - last_word_ms  # 正值 = 語音比文字晚結束
            if lead_gap > ONSET_MARGIN_MS:
                flags.append(f"句首有未對應文字的語音 {lead_gap / 1000:.2f}s")
                bump("句首有未對應文字的語音")
                worst_lead.append((lead_gap, clip_id))
            if tail_gap > ONSET_MARGIN_MS:
                flags.append(f"句尾有未對應文字的語音 {tail_gap / 1000:.2f}s")
                bump("句尾有未對應文字的語音")
                worst_tail.append((tail_gap, clip_id))
        if onset_ms > SILENCE_MS:
            flags.append(f"句首多餘靜音 {onset_ms / 1000:.2f}s")
            bump("句首多餘靜音")
        if dur_ms - offset_ms > SILENCE_MS and offset_ms >= 0:
            flags.append(f"句尾多餘靜音 {(dur_ms - offset_ms) / 1000:.2f}s")
            bump("句尾多餘靜音")

        report[clip_id] = {
            "onset_ms": onset_ms,
            "offset_ms": offset_ms,
            "duration_ms": dur_ms,
            "first_word_ms": int(words[0][0] * 1000) if words else None,
            "last_word_ms": int(words[-1][1] * 1000) if words else None,
            "word_count": len(words),
            "flags": flags,
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    flagged = sum(1 for value in report.values() if value["flags"])
    print(f"\n[匯總] {len(report)} 句，有標記 {flagged} 句")
    for name, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {name}: {count}")

    if worst_lead:
        worst_lead.sort(reverse=True)
        print("\n[句首語音早於文字 最嚴重 10 句]")
        for gap, clip_id in worst_lead[:10]:
            print(f"  {clip_id}  +{gap / 1000:.2f}s")
    if worst_tail:
        worst_tail.sort(reverse=True)
        print("\n[句尾語音晚於文字 最嚴重 10 句]")
        for gap, clip_id in worst_tail[:10]:
            print(f"  {clip_id}  +{gap / 1000:.2f}s")

    print(f"\n[輸出] {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
