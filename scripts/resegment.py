"""依 word 時間戳重新切齊句子，產生 v2 切句資料集。

背景：v1 切句直接沿用 Whisper segment 邊界，常把句子切在句中。
本腳本改以「字詞級時間戳」重新分組：

  1. 分組規則：停頓 > 0.6s、前字為句讀（。！？…）、超過 10 秒、超過 50 字，任一成立即斷句
  2. 過短（< 1 秒）的組向後合併，直到 >= 1 秒或超過 10 秒
  3. 切點取相鄰字詞之間的中點（首尾句另加 0.15s / 0.25s padding），確保不切到字
  4. 文字 = 舊 segment 文字的串接；若使用者已修正過舊句文字，採用修正後版本
  5. 標記映射：新句涵蓋的舊句中，任一為 ng 即 ng；否則有 ok 即 ok；全未標記則未標記
  6. 品質判定沿用 prepare_audio 的量測與 judge，重新計算

輸出：
  work\\wav2\\*.wav、work\\wav2\\manifest.jsonl、work\\wav2\\mapping.json

原檔只讀；本腳本只讀 work\\raw_copy、work\\transcript、work\\wav、work\\review。

用法：
  C:\\Users\\ayore\\.conda\\envs\\whisper-subs\\python.exe scripts\\resegment.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from prepare_audio import (
    PEAK_TARGET,
    TARGET_RATE,
    decode_mono,
    judge,
    measure,
    write_wav,
)

PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_DIR / "work" / "raw_copy"
TRANSCRIPT_DIR = PROJECT_DIR / "work" / "transcript"
OLD_WAV_DIR = PROJECT_DIR / "work" / "wav"
NEW_WAV_DIR = PROJECT_DIR / "work" / "wav2"
REVIEW_RESULT = PROJECT_DIR / "work" / "review" / "review_result.json"

# 分組參數（每次調整需在 PROJECT.md 記錄理由）
PAUSE_S = 0.6  # 字詞間停頓超過此值即斷句
MAX_DUR = 10.0  # 單句上限，與 piper 訓練需求一致（用於 judge）
# 分組時的實際上限：需扣除邊界 padding 與句間靜音中點（最多各 0.3s），
# 否則組出來的句子加上邊界後會超過 10s 被 judge 全數丟棄
GROUP_MAX_DUR = 9.4
MIN_DUR = 1.0  # 單句下限，過短向後合併
MAX_CHARS = 50  # 單句字數上限
START_PAD = 0.15  # 句首補 0.15 秒
END_PAD = 0.25  # 句尾補 0.25 秒
SENT_END = "。！？!?…‥"  # 句讀（不含頓點，避免把口語短句切碎）


def reconfigure_stdout() -> None:
    """Windows 主控台預設 cp950，強制 UTF-8 避免亂碼。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_review() -> tuple[dict, dict]:
    """讀取使用者標記與文字修正。"""
    if not REVIEW_RESULT.is_file():
        return {}, {}
    data = json.loads(REVIEW_RESULT.read_text(encoding="utf-8"))
    return data.get("marks", {}), data.get("texts", {})


def load_old_manifest() -> tuple[dict, dict]:
    """回傳 (以檔案+時間為 key 的索引, 以舊 id 為 key 的索引)。"""
    by_key: dict = {}
    by_id: dict = {}
    path = OLD_WAV_DIR / "manifest.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"找不到 v1 manifest：{path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        by_key[(row["file"], round(row["start"], 2), round(row["end"], 2))] = row
        if row.get("id"):
            by_id[row["id"]] = row
    return by_key, by_id


def build_words(segments: list[dict], file_label: str, old_by_key: dict) -> list[dict]:
    """把逐字稿段落攤平成字詞串流，記錄所屬舊 segment。"""
    words: list[dict] = []
    for seg in segments:
        raw_words = seg.get("words") or []
        if raw_words:
            for w in raw_words:
                words.append(
                    {
                        "t": w["w"],
                        "s": float(w["s"]),
                        "e": float(w["e"]),
                        "seg_i": seg["i"],
                        "wi": len(words),
                    }
                )
        else:
            # 沒有 word 時間戳時，退化為整段當一個單位
            words.append(
                {
                    "t": seg["text"],
                    "s": float(seg["start"]),
                    "e": float(seg["end"]),
                    "seg_i": seg["i"],
                    "wi": len(words),
                }
            )
        seg_key = (file_label, round(float(seg["start"]), 2), round(float(seg["end"]), 2))
        old_by_key.setdefault(seg_key, {"text": seg["text"], "id": None, "status": None})
    return words


def group_words(words: list[dict]) -> list[list[dict]]:
    """依停頓、句讀、時長、字數把字詞分組為句子。"""
    groups: list[list[dict]] = []
    current: list[dict] = []
    for word in words:
        if current:
            prev = current[-1]
            cand_dur = word["e"] - current[0]["s"]
            cand_chars = sum(len(item["t"]) for item in current) + len(word["t"])
            too_long = cand_dur > GROUP_MAX_DUR or cand_chars > MAX_CHARS
            pause = word["s"] - prev["e"] > PAUSE_S
            punct = prev["t"].rstrip().endswith(tuple(SENT_END))
            if too_long or pause or punct:
                groups.append(current)
                current = []
        current.append(word)
    if current:
        groups.append(current)

    # 過短的組向後合併
    merged: list[list[dict]] = []
    index = 0
    while index < len(groups):
        group = list(groups[index])
        while (group[-1]["e"] - group[0]["s"]) < MIN_DUR and index + 1 < len(groups):
            nxt = groups[index + 1]
            if nxt[-1]["e"] - group[0]["s"] > GROUP_MAX_DUR:
                break
            group.extend(nxt)
            index += 1
        merged.append(group)
        index += 1
    return merged


def resolve_text(seg_indices: list[int], segments_by_index: dict, old_by_key: dict,
                 file_label: str, texts: dict) -> tuple[str, str]:
    """回傳 (原稿文字, 含使用者修正的文字)。"""
    original_parts: list[str] = []
    effective_parts: list[str] = []
    for seg_i in seg_indices:
        seg = segments_by_index[seg_i]
        key = (file_label, round(float(seg["start"]), 2), round(float(seg["end"]), 2))
        row = old_by_key.get(key, {})
        base = row.get("text") or seg["text"]
        original_parts.append(base)
        old_id = row.get("id")
        edited = texts.get(old_id) if old_id else None
        effective_parts.append(edited if edited else base)
    return "".join(original_parts), "".join(effective_parts)


def resolve_mark(seg_indices: list[int], segments_by_index: dict, old_by_key: dict,
                 file_label: str, marks: dict) -> str | None:
    """映射舊標記：任一 ng 即 ng，否則有 ok 即 ok，再否則 skip，全未標記則 None。"""
    found: list[str] = []
    for seg_i in seg_indices:
        seg = segments_by_index[seg_i]
        key = (file_label, round(float(seg["start"]), 2), round(float(seg["end"]), 2))
        old_id = old_by_key.get(key, {}).get("id")
        if old_id and old_id in marks:
            found.append(marks[old_id])
    if "ng" in found:
        return "ng"
    if "ok" in found:
        return "ok"
    if "skip" in found:
        return "skip"
    return None


def main() -> int:
    reconfigure_stdout()
    NEW_WAV_DIR.mkdir(parents=True, exist_ok=True)

    marks, texts = load_review()
    old_by_key, _ = load_old_manifest()
    transcripts = {
        p.stem: p for p in TRANSCRIPT_DIR.glob("*.json") if p.stem != "summary"
    }
    audio_files = sorted(
        p for p in RAW_DIR.iterdir()
        if p.suffix.lower() in {".m4a", ".mp3", ".wav", ".flac"}
    )
    if not audio_files:
        print(f"[錯誤] {RAW_DIR} 內沒有音檔")
        return 1

    manifest_rows: list[dict] = []
    mapping: dict = {}
    counts = {"pass": 0, "flag": 0, "reject": 0}
    mark_counts: dict = {"ok": 0, "ng": 0, "skip": 0, None: 0}
    total_dur = 0.0
    ok_dur = 0.0

    for file_index, audio_path in enumerate(audio_files, 1):
        transcript_path = transcripts.get(audio_path.stem)
        if transcript_path is None:
            print(f"[略過] 找不到逐字稿：{audio_path.name}")
            continue
        data = json.loads(transcript_path.read_text(encoding="utf-8"))
        segments = data.get("segments", [])
        segments_by_index = {seg["i"]: seg for seg in segments}

        def old_row(seg_i: int) -> dict:
            """以 (檔名, 起, 迄) 取得 v1 manifest 列。"""
            seg = segments_by_index[seg_i]
            key = (audio_path.name, round(float(seg["start"]), 2), round(float(seg["end"]), 2))
            return old_by_key.get(key, {})

        words = build_words(segments, audio_path.name, old_by_key)
        if not words:
            print(f"[略過] 沒有字詞時間戳：{audio_path.name}")
            continue
        groups = group_words(words)
        print(f"\n=== [{file_index}] {audio_path.name}（{len(segments)} 舊段 -> {len(groups)} 新句）===")

        audio = decode_mono(audio_path)
        audio_len = len(audio) / TARGET_RATE
        file_seq = 0

        for group in groups:
            file_seq += 1
            seg_indices = sorted({item["seg_i"] for item in group})
            first, last = group[0], group[-1]
            idx_in_words = first["wi"]
            # 句首：與前一個字的間隙取一半，但最多補 START_PAD，避免把整段靜音切進來
            if idx_in_words > 0:
                gap_prev = first["s"] - words[idx_in_words - 1]["e"]
                start = first["s"] - (min(START_PAD, gap_prev / 2) if gap_prev > 0 else 0.0)
            else:
                start = max(0.0, first["s"] - START_PAD)
            # 找下一個字做句尾邊界（不得切進最後一個字，同樣限制 padding）
            if idx_in_words + len(group) < len(words):
                gap_next = words[idx_in_words + len(group)]["s"] - last["e"]
                end = last["e"] + (min(END_PAD, gap_next / 2) if gap_next > 0 else 0.0)
            else:
                end = min(audio_len, last["e"] + END_PAD)
            end = max(end, last["e"])
            start = max(0.0, start)
            end = min(audio_len, end)
            if start >= first["s"]:
                # 前一個字的時間戳與本句重疊，退回句首 pad
                start = max(0.0, first["s"] - START_PAD)
            if end <= start:
                continue

            duration = round(end - start, 3)
            sample_start = int(start * TARGET_RATE)
            sample_end = int(end * TARGET_RATE)
            piece = audio[sample_start:sample_end]
            if len(piece) == 0:
                continue

            metrics = measure(piece)
            nospeech = max(
                (old_row(i).get("no_speech_prob") or 0.0 for i in seg_indices),
                default=0.0,
            )
            status, reasons = judge(metrics, {"no_speech_prob": nospeech}, duration)

            original_text, effective_text = resolve_text(
                seg_indices, segments_by_index, old_by_key, audio_path.name, texts
            )
            mark = resolve_mark(seg_indices, segments_by_index, old_by_key, audio_path.name, marks)

            clip_id = f"f{file_index:02d}_n{file_seq:04d}"
            counts[status] += 1
            mark_counts[mark] += 1
            total_dur += duration
            if mark == "ok":
                ok_dur += duration

            if status == "reject":
                manifest_rows.append(
                    {
                        "id": None,
                        "status": status,
                        "reasons": reasons,
                        "file": audio_path.name,
                        "start": round(start, 3),
                        "end": round(end, 3),
                        "duration_s": duration,
                        "text": original_text,
                    }
                )
                continue

            # metrics 的 peak 為 dBFS，轉回線性值再算增益
            peak_linear = 10 ** (metrics["peak_dbfs"] / 20)
            gain = PEAK_TARGET / max(peak_linear, 1e-6)
            out_path = NEW_WAV_DIR / f"{clip_id}.wav"
            write_wav(out_path, piece * gain)

            manifest_rows.append(
                {
                    "id": clip_id,
                    "status": status,
                    "reasons": reasons,
                    "file": audio_path.name,
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "duration_s": duration,
                    "text": original_text,
                    "avg_logprob": None,
                    "no_speech_prob": round(float(nospeech), 4),
                    **metrics,
                    "gain_db": round(20.0 * math.log10(max(gain, 1e-6)), 2),
                    "old_ids": [old_row(i).get("id") for i in seg_indices],
                    "mapped_mark": mark,
                }
            )
            mapping[clip_id] = {
                "old_ids": [old_row(i).get("id") for i in seg_indices],
                "mark": mark,
                "text_original": original_text,
                "text_effective": effective_text,
            }

    manifest_path = NEW_WAV_DIR / "manifest.jsonl"
    with manifest_path.open("w", encoding="utf-8") as handle:
        for row in manifest_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    (NEW_WAV_DIR / "mapping.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"\n[匯總] 新句 {len(manifest_rows)} 句："
        f"pass={counts['pass']} flag={counts['flag']} reject={counts['reject']}"
    )
    print(
        f"[標記映射] ok={mark_counts['ok']} ng={mark_counts['ng']} "
        f"skip={mark_counts['skip']} 未標記={mark_counts[None]}"
    )
    print(
        f"[時長] 全部 {total_dur / 60:.2f} 分鐘，映射為可用 {ok_dur / 60:.2f} 分鐘"
    )
    print(f"[清單] {manifest_path}")
    print(f"[映射] {NEW_WAV_DIR / 'mapping.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
