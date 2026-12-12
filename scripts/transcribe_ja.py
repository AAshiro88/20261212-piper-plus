"""以 faster-whisper 產生日文逐字稿（帶字詞時間戳）。

分工說明：本腳本只「呼叫」20261017-whisper-subs 專案的 conda 環境與已下載模型，
不修改該專案的任何檔案、不寫入其 output 目錄，也不需要再下載模型。
刻意不使用該專案的 transcribe.py，原因有二：
  1. 其 config.json 固定啟用 OpenCC s2twp，會把日文漢字改寫成繁體（例：国→國）。
  2. 其 initial_prompt 為「繁體中文。」，會干擾日文解碼。
輸出為 JSON（含 word 時間戳）與純文字，供後續切句與品質篩選使用。

用法：
  C:\\Users\\ayore\\.conda\\envs\\whisper-subs\\python.exe scripts\\transcribe_ja.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# 專案根目錄（本檔位於 scripts\ 下）
PROJECT_DIR = Path(__file__).resolve().parents[1]
# 借用的 whisper-subs 專案（唯讀）
WHISPER_PROJECT = Path(r"D:\claudeFile\20261017-whisper-subs")
MODELS_DIR = WHISPER_PROJECT / "models"
HF_HUB_CACHE = MODELS_DIR / "faster-whisper"

# 必須在 import faster_whisper / huggingface_hub 之前設定
os.environ.setdefault("HF_HOME", str(MODELS_DIR))
os.environ.setdefault("HF_HUB_CACHE", str(HF_HUB_CACHE))
# 強制離線：模型不在本機就直接失敗，避免誤觸下載
os.environ.setdefault("HF_HUB_OFFLINE", "1")

DEFAULT_INPUT = PROJECT_DIR / "work" / "raw_copy"
DEFAULT_OUTPUT = PROJECT_DIR / "work" / "transcript"


def reconfigure_stdout() -> None:
    """Windows 主控台預設 cp950，強制 UTF-8 避免路徑或輸出亂碼。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def find_local_model(model_name: str) -> str | None:
    """在 whisper-subs 的模型快取中尋找已下載的 snapshot 目錄。

    找得到就回傳絕對路徑（faster-whisper 會當作本地模型目錄，零下載），
    找不到回傳 None，改用模型名稱走快取。
    """
    needle = model_name.replace("/", "--")
    if not HF_HUB_CACHE.is_dir():
        return None
    for repo_dir in sorted(HF_HUB_CACHE.glob("models--*")):
        if needle not in repo_dir.name:
            continue
        snapshots = sorted(
            (p for p in (repo_dir / "snapshots").glob("*") if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for snap in snapshots:
            if (snap / "model.bin").is_file() and (snap / "config.json").is_file():
                return str(snap)
    return None


def load_model(model_name: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel

    local = find_local_model(model_name)
    if local:
        print(f"[模型] 使用本機快取：{local}")
        return WhisperModel(local, device=device, compute_type=compute_type)

    print(f"[模型] 快取中找不到 {model_name}，改用名稱解析（HF_HUB_OFFLINE=1，不會下載）")
    return WhisperModel(
        model_name,
        device=device,
        compute_type=compute_type,
        download_root=str(HF_HUB_CACHE),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="以 faster-whisper 產生日文逐字稿")
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT), help="音檔資料夾")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="輸出資料夾")
    parser.add_argument("--model", default="large-v3", help="faster-whisper 模型名稱")
    parser.add_argument("--device", default="cuda", choices=("cuda", "cpu"))
    parser.add_argument("--compute-type", default="float16", help="例如 float16 / int8_float16")
    parser.add_argument("--language", default="ja", help="語言代碼，預設 ja")
    parser.add_argument("--beam-size", type=int, default=5)
    return parser.parse_args()


def transcribe_file(model, path: Path, args: argparse.Namespace) -> dict:
    options = {
        "language": args.language or None,
        "task": "transcribe",
        "beam_size": args.beam_size,
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500, "speech_pad_ms": 200},
        # 關閉前後文關聯，避免模型陷入重複迴圈
        "condition_on_previous_text": False,
        "word_timestamps": True,
        "no_speech_threshold": 0.6,
        "log_prob_threshold": -1.0,
        "compression_ratio_threshold": 2.4,
        "temperature": [0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
        # 不給 initial_prompt：避免中文提示干擾日文解碼
    }

    started = time.perf_counter()
    segments_iter, info = model.transcribe(str(path), **options)
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    detected = str(getattr(info, "language", "")) or "?"

    segments = []
    for seg in segments_iter:
        text = (seg.text or "").strip()
        if not text:
            continue
        words = [
            {"w": w.word, "s": round(w.start, 3), "e": round(w.end, 3)}
            for w in (seg.words or [])
        ]
        segments.append(
            {
                "i": len(segments) + 1,
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "dur": round(seg.end - seg.start, 3),
                "text": text,
                "avg_logprob": round(float(seg.avg_logprob), 4),
                "no_speech_prob": round(float(seg.no_speech_prob), 4),
                "words": words,
            }
        )

    elapsed = time.perf_counter() - started
    speech = sum(item["dur"] for item in segments)
    logprobs = [item["avg_logprob"] for item in segments]
    in_range = sum(1 for item in segments if 1.0 <= item["dur"] <= 10.0)
    low_conf = [item for item in segments if item["avg_logprob"] < -1.0]
    suspicious = [item for item in segments if item["no_speech_prob"] > 0.6]

    result = {
        "source": str(path),
        "language_detected": detected,
        "audio_duration_s": round(duration, 2),
        "speech_duration_s": round(speech, 2),
        "segment_count": len(segments),
        "segment_in_1_10s": in_range,
        "mean_avg_logprob": round(sum(logprobs) / len(logprobs), 4) if logprobs else None,
        "low_confidence_count": len(low_conf),
        "no_speech_flagged_count": len(suspicious),
        "elapsed_s": round(elapsed, 1),
        "x_realtime": round(duration / elapsed, 1) if elapsed > 0 else None,
        "segments": segments,
    }
    return result


def main() -> int:
    reconfigure_stdout()
    args = parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    audio_exts = {".m4a", ".mp3", ".wav", ".flac", ".ogg", ".opus", ".mp4", ".mkv"}
    files = sorted(
        p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in audio_exts
    )
    if not files:
        print(f"[錯誤] {input_dir} 內沒有音檔")
        return 1

    print(f"[輸入] {len(files)} 個檔案：{input_dir}")
    model = load_model(args.model, args.device, args.compute_type)

    summary = []
    for index, path in enumerate(files, 1):
        print(f"\n=== [{index}/{len(files)}] {path.name} ===")
        try:
            result = transcribe_file(model, path, args)
        except Exception as error:  # noqa: BLE001 - 單檔失敗不中斷批次
            print(f"[失敗] {path.name}: {type(error).__name__}: {error}")
            summary.append({"source": str(path), "error": str(error)})
            continue

        out_json = output_dir / f"{path.stem}.json"
        out_txt = output_dir / f"{path.stem}.txt"
        out_json.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        out_txt.write_text(
            "\n".join(item["text"] for item in result["segments"]), encoding="utf-8"
        )

        print(
            f"[完成] 語言={result['language_detected']} "
            f"音檔={result['audio_duration_s']}s 語音={result['speech_duration_s']}s "
            f"段數={result['segment_count']}（1-10s 內 {result['segment_in_1_10s']}） "
            f"平均 logprob={result['mean_avg_logprob']} "
            f"低信心={result['low_confidence_count']} "
            f"無語音嫌疑={result['no_speech_flagged_count']} "
            f"耗時={result['elapsed_s']}s（{result['x_realtime']} 倍速）"
        )
        summary.append({k: v for k, v in result.items() if k != "segments"})

    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n[匯總] {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
