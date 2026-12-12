"""以 NVIDIA NVCF 免費端點（whisper-large-v3, gRPC）重新辨識 v2 切句文字。

背景：本機 faster-whisper large-v3 的文字在部分句子明顯失真（如 f03_n0016），
改用 NVCF 端點重新辨識作為第二來源，產物放 work\\asr\\，不動 work\\wav2\\ 與試聽頁。

金鑰即時從 opencode auth.json 讀取，不寫入任何檔案或 log。

輸出：work\\asr\\nv_whisper.jsonl（每列 {id, text, words, duration_s, error}）

用法（續跑：已存在的 id 會跳過）：
  D:\\claudeFile\\20261212-piper-plus\\.venv\\Scripts\\python.exe scripts\\transcribe_nvcf.py
"""

from __future__ import annotations

import json
import sys
import time
import wave
from pathlib import Path

import riva.client

PROJECT_DIR = Path(__file__).resolve().parents[1]
WAV_DIR = PROJECT_DIR / "work" / "wav2"
MANIFEST = WAV_DIR / "manifest.jsonl"
MAPPING_PATH = WAV_DIR / "mapping.json"
OUT_DIR = PROJECT_DIR / "work" / "asr"
OUT_PATH = OUT_DIR / "nv_whisper.jsonl"
AUTH_JSON = Path(r"C:\Users\ayore\.local\share\opencode\auth.json")

# NVCF 上支援 HTTP 以外的日文模型僅 whisper-large-v3 與 parakeet-1.1b-multilingual；
# 抽樣顯示 whisper 文字品質明顯較佳，故採用 whisper（function id 為公開文件所列）
FUNCTION_ID = "b702f636-f60c-4a3d-a6f4-f3568c13bd7d"
LANGUAGE = "ja-JP"
MAX_RETRY = 3
RETRY_WAIT_S = 3.0


def reconfigure_stdout() -> None:
    """Windows 主控台預設 cp950，強制 UTF-8 避免亂碼。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def load_key() -> str:
    """從 opencode auth.json 讀取 NVIDIA 金鑰（不印出、不落盤）。"""
    data = json.loads(AUTH_JSON.read_text(encoding="utf-8"))
    key = data.get("nvidia", {}).get("key")
    if not key:
        raise RuntimeError("auth.json 內找不到 nvidia key")
    return key


def load_done_ids() -> set[str]:
    """讀取已完成的 id，支援續跑。"""
    if not OUT_PATH.is_file():
        return set()
    done: set[str] = set()
    for line in OUT_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            done.add(json.loads(line)["id"])
    return done


def read_wav(path: Path) -> tuple[int, bytes]:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError(f"僅支援 16-bit PCM：{path.name} 為 {width * 8}-bit")
    if channels != 1:
        raise ValueError(f"僅支援單聲道：{path.name} 為 {channels} 聲道")
    return rate, frames


def transcribe(service: riva.client.ASRService, path: Path) -> dict:
    """辨識單一檔案，含重試；回傳含文字與字詞時間戳的資料列。"""
    rate, frames = read_wav(path)
    config = riva.client.RecognitionConfig(
        encoding=riva.client.AudioEncoding.LINEAR_PCM,
        sample_rate_hertz=rate,
        language_code=LANGUAGE,
        max_alternatives=1,
        enable_word_time_offsets=True,
        enable_automatic_punctuation=True,
    )
    last_error = ""
    for attempt in range(1, MAX_RETRY + 1):
        try:
            response = service.offline_recognize(frames, config)
            break
        except Exception as error:  # noqa: BLE001 - 逐句容錯，重試後記錄錯誤
            last_error = f"{type(error).__name__}: {error}"
            if attempt < MAX_RETRY:
                time.sleep(RETRY_WAIT_S * attempt)
    else:
        return {"id": path.stem, "text": None, "words": [], "error": last_error[:500]}

    if not response.results or not response.results[0].alternatives:
        return {"id": path.stem, "text": "", "words": [], "error": "empty_result"}

    alternative = response.results[0].alternatives[0]
    words = [
        {
            "word": w.word,
            "start_ms": int(w.start_time),
            "end_ms": int(w.end_time),
        }
        for w in alternative.words
    ]
    return {
        "id": path.stem,
        "text": alternative.transcript.strip(),
        "words": words,
        "error": None,
    }


def main() -> int:
    reconfigure_stdout()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    if not MANIFEST.is_file():
        print(f"[錯誤] 找不到 manifest：{MANIFEST}")
        return 1

    targets = []
    # 只重辨 resegment 產生的句子（mapping 有登記者）；
    # 其他來源（如 f05 rainbow-fart）文字為人工整理稿，不需要 NV 重辨
    mapping_ids = (
        set(json.loads(MAPPING_PATH.read_text(encoding="utf-8")).keys())
        if MAPPING_PATH.is_file()
        else set()
    )
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("id"):
            targets.append(row["id"])
    skipped = [clip_id for clip_id in targets if clip_id not in mapping_ids]
    targets = [clip_id for clip_id in targets if clip_id in mapping_ids]
    if skipped:
        print(f"[略過] 非 resegment 來源 {len(skipped)} 句（文字為人工稿，不重辨）")

    done = load_done_ids()
    todo = [clip_id for clip_id in targets if clip_id not in done]
    print(f"[清單] 共 {len(targets)} 句，已完成 {len(done)}，本次待辦 {len(todo)}")
    if not todo:
        print("[完成] 全部已辨識")
        return 0

    service = riva.client.ASRService(
        riva.client.Auth(
            uri="grpc.nvcf.nvidia.com:443",
            use_ssl=True,
            metadata_args=[
                ["function-id", FUNCTION_ID],
                ["authorization", f"Bearer {load_key()}"],
            ],
        )
    )

    ok_count = 0
    err_count = 0
    started = time.time()
    with OUT_PATH.open("a", encoding="utf-8") as handle:
        for index, clip_id in enumerate(todo, 1):
            path = WAV_DIR / f"{clip_id}.wav"
            if not path.is_file():
                row = {"id": clip_id, "text": None, "words": [], "error": "missing_wav"}
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                err_count += 1
                continue
            row = transcribe(service, path)
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()
            if row["error"]:
                err_count += 1
                print(f"[{index}/{len(todo)}] {clip_id} 錯誤：{row['error'][:120]}")
            else:
                ok_count += 1
                if index % 20 == 0:
                    elapsed = time.time() - started
                    print(f"[{index}/{len(todo)}] 已完成，耗時 {elapsed:.0f}s")

    elapsed = time.time() - started
    print(f"\n[匯總] 成功 {ok_count}，失敗 {err_count}，耗時 {elapsed:.0f}s")
    print(f"[輸出] {OUT_PATH}")
    return 0 if err_count == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
