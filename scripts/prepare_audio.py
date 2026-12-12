"""依逐字稿把原始語料切成 piper 訓練用的單句 WAV，並量測品質指標。

流程：
  1. 以 PyAV 解碼 work\\raw_copy 內音檔，重採樣為 22050 Hz 單聲道 float32
  2. 依 work\\transcript\\*.json 的段落時間戳切句
  3. 峰值正規化到 -0.45 dBFS（0.95），輸出 16-bit PCM WAV 到 work\\wav
  4. 量測每句的時長、峰值、RMS、靜音比、能量動態、溢位比例，連同逐字稿信心值
     寫入 work\\wav\\manifest.jsonl，並標記 pass / flag / reject 與原因

原檔只讀：本腳本只讀 work\\raw_copy，不寫入 voice\\。

用法：
  C:\\Users\\ayore\\.conda\\envs\\whisper-subs\\python.exe scripts\\prepare_audio.py
"""

from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import av
import numpy as np

PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_DIR / "work" / "raw_copy"
TRANSCRIPT_DIR = PROJECT_DIR / "work" / "transcript"
WAV_DIR = PROJECT_DIR / "work" / "wav"

TARGET_RATE = 22050
PEAK_TARGET = 0.95  # 約 -0.45 dBFS

# 品質門檻（每次調整都需在 PROJECT.md 記錄理由）
MIN_DUR, MAX_DUR = 1.0, 10.0  # piper 單句長度要求
MIN_PEAK_DBFS = -40.0  # 低於此視為過小聲
MIN_ENERGY_STD_DB = 6.0  # 低於此視為能量過於平穩，疑似持續 BGM
SILENCE_THRESHOLD_DBFS = -50.0
NO_SPEECH_PROB_LIMIT = 0.6


def reconfigure_stdout() -> None:
    """Windows 主控台預設 cp950，強制 UTF-8 避免亂碼。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def decode_mono(path: Path) -> np.ndarray:
    """解碼為 22050 Hz 單聲道 float32。"""
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=TARGET_RATE)
    chunks: list[np.ndarray] = []
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        raise RuntimeError(f"解碼後沒有音訊資料：{path.name}")
    return np.concatenate(chunks).astype(np.float32)


def dbfs(value: float) -> float:
    """線性振幅轉 dBFS。"""
    return 20.0 * np.log10(max(float(value), 1e-10))


def measure(segment: np.ndarray) -> dict:
    """量測單句的品質指標。"""
    frame = int(TARGET_RATE * 0.1)  # 100 ms
    n_frames = max(len(segment) // frame, 1)
    frame_rms = np.array(
        [
            np.sqrt(np.mean(segment[i * frame : (i + 1) * frame] ** 2) + 1e-12)
            for i in range(n_frames)
        ]
    )
    frame_db = 20.0 * np.log10(np.maximum(frame_rms, 1e-10))
    peak = float(np.max(np.abs(segment))) if len(segment) else 0.0
    rms = float(np.sqrt(np.mean(segment**2))) if len(segment) else 0.0
    return {
        "peak_dbfs": round(dbfs(peak), 2),
        "rms_dbfs": round(dbfs(rms), 2),
        "silence_ratio": round(float(np.mean(frame_db < SILENCE_THRESHOLD_DBFS)), 3),
        "energy_std_db": round(float(np.std(frame_db)), 2),
        "clipped_ratio": round(float(np.mean(np.abs(segment) >= 0.999)), 5),
    }


def write_wav(path: Path, data: np.ndarray) -> None:
    """寫出 22050 Hz 單聲道 16-bit PCM WAV。"""
    pcm = (np.clip(data, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(TARGET_RATE)
        handle.writeframes(pcm.tobytes())


def judge(metrics: dict, transcript: dict, duration: float) -> tuple[str, list[str]]:
    """依規則判定 pass / flag / reject，回傳狀態與原因。"""
    reasons: list[str] = []
    status = "pass"

    if duration < MIN_DUR:
        reasons.append(f"過短 {duration:.2f}s < {MIN_DUR}s")
    elif duration > MAX_DUR:
        reasons.append(f"過長 {duration:.2f}s > {MAX_DUR}s")

    if metrics["peak_dbfs"] < MIN_PEAK_DBFS:
        reasons.append(f"過小聲 peak {metrics['peak_dbfs']} dBFS")

    if transcript.get("no_speech_prob", 0) > NO_SPEECH_PROB_LIMIT:
        reasons.append(f"疑似非語音 no_speech_prob={transcript['no_speech_prob']}")
        status = "flag"

    if metrics["energy_std_db"] < MIN_ENERGY_STD_DB:
        reasons.append(f"能量過於平穩 std={metrics['energy_std_db']}dB，疑似 BGM")
        status = "flag"

    if metrics["clipped_ratio"] > 0:
        reasons.append(f"原始溢位比例 {metrics['clipped_ratio']}")
        status = "flag" if status == "pass" else status

    if any(reason.startswith(("過短", "過長", "過小聲")) for reason in reasons):
        status = "reject"
    return status, reasons


def main() -> int:
    reconfigure_stdout()
    WAV_DIR.mkdir(parents=True, exist_ok=True)

    transcripts = {p.stem: p for p in TRANSCRIPT_DIR.glob("*.json") if p.stem != "summary"}
    audio_files = sorted(
        p for p in RAW_DIR.iterdir() if p.suffix.lower() in {".m4a", ".mp3", ".wav", ".flac"}
    )
    if not audio_files:
        print(f"[錯誤] {RAW_DIR} 內沒有音檔")
        return 1

    manifest_path = WAV_DIR / "manifest.jsonl"
    counts = {"pass": 0, "flag": 0, "reject": 0}
    total_speech = 0.0
    kept_speech = 0.0

    with manifest_path.open("w", encoding="utf-8") as manifest:
        for file_index, audio_path in enumerate(audio_files, 1):
            transcript_path = transcripts.get(audio_path.stem)
            if transcript_path is None:
                print(f"[略過] 找不到逐字稿：{audio_path.name}")
                continue

            data = json.loads(transcript_path.read_text(encoding="utf-8"))
            segments = data.get("segments", [])
            print(f"\n=== [{file_index}] {audio_path.name}（{len(segments)} 段）===")
            audio = decode_mono(audio_path)

            for seg in segments:
                start = max(int(seg["start"] * TARGET_RATE), 0)
                end = min(int(seg["end"] * TARGET_RATE), len(audio))
                if end <= start:
                    continue
                piece = audio[start:end]
                duration = round((end - start) / TARGET_RATE, 3)
                total_speech += duration

                metrics = measure(piece)
                status, reasons = judge(metrics, seg, duration)
                counts[status] += 1

                if status == "reject":
                    record = {
                        "id": None,
                        "status": status,
                        "reasons": reasons,
                        "file": audio_path.name,
                        "start": seg["start"],
                        "end": seg["end"],
                        "duration_s": duration,
                        "text": seg["text"],
                    }
                    manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
                    continue

                clip_id = f"f{file_index:02d}_s{seg['i']:04d}"
                out_path = WAV_DIR / f"{clip_id}.wav"
                gain = PEAK_TARGET / max(metrics_raw_peak(piece), 1e-6)
                write_wav(out_path, piece * gain)
                kept_speech += duration

                record = {
                    "id": clip_id,
                    "status": status,
                    "reasons": reasons,
                    "file": audio_path.name,
                    "start": seg["start"],
                    "end": seg["end"],
                    "duration_s": duration,
                    "text": seg["text"],
                    "avg_logprob": seg.get("avg_logprob"),
                    "no_speech_prob": seg.get("no_speech_prob"),
                    **metrics,
                    "gain_db": round(20.0 * np.log10(max(gain, 1e-6)), 2),
                }
                manifest.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(
        f"\n[匯總] pass={counts['pass']} flag={counts['flag']} reject={counts['reject']} | "
        f"語音總長 {total_speech:.1f}s -> 保留 {kept_speech:.1f}s（{kept_speech / 60:.2f} 分鐘）"
    )
    print(f"[清單] {manifest_path}")
    return 0


def metrics_raw_peak(piece: np.ndarray) -> float:
    """取得正規化前的峰值。"""
    return float(np.max(np.abs(piece))) if len(piece) else 0.0


if __name__ == "__main__":
    raise SystemExit(main())
