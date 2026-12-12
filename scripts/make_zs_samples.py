"""零樣本克隆實驗：zs-v1 base + CAM++ 聲紋，用 3 個參考音檔合成 6 句測試句。

參考音檔（work\\wav2\\，唯讀）：
  A = f05_n0027（高動態「氣勢」）  B = f05_n0001（中動態）  C = f05_n0041（低動態「輕柔」）

輸出：train\\ab\\zs_refA|B|C\\zs_refX_testN.wav（N=1–6，與 A/B 頁面接軌）

用法：
  D:\\claudeFile\\20261212-piper-plus\\.venv\\Scripts\\python.exe scripts\\make_zs_samples.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
ZS_DIR = PROJECT_DIR / "train" / "zs"
BASE_ONNX = ZS_DIR / "base.onnx"
CONFIG = ZS_DIR / "config.json"
CAMPPLUS = ZS_DIR / "campplus.onnx"
AB_DIR = PROJECT_DIR / "train" / "ab"
SENTENCES_PATH = PROJECT_DIR / "train" / "test_sentences.json"

REFS = [
    ("zs_refA", PROJECT_DIR / "work" / "wav2" / "f05_n0027.wav"),
    ("zs_refB", PROJECT_DIR / "work" / "wav2" / "f05_n0001.wav"),
    ("zs_refC", PROJECT_DIR / "work" / "wav2" / "f05_n0041.wav"),
]


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> int:
    reconfigure_stdout()
    for path in (BASE_ONNX, CONFIG, CAMPPLUS):
        if not path.is_file():
            print(f"[錯誤] 找不到 {path}，請先下載 zs-v1 bundle")
            return 1
    sentences = json.loads(SENTENCES_PATH.read_text(encoding="utf-8"))

    python = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"
    env_base = {"PYTHONIOENCODING": "utf-8"}

    for name, ref_path in REFS:
        if not ref_path.is_file():
            print(f"[錯誤] 找不到參考音檔 {ref_path}")
            return 1
        out_dir = AB_DIR / name
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== {name}（參考：{ref_path.name}）===")
        for index, sentence in enumerate(sentences, 1):
            tmp_dir = out_dir / f"_tmp{index}"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(
                [
                    str(python), "-m", "piper_train.infer_onnx",
                    "--model", str(BASE_ONNX),
                    "--config", str(CONFIG),
                    "--output-dir", str(tmp_dir),
                    "--text", sentence["text"],
                    "--language", sentence["lang"],
                    "--speaker-audio", str(ref_path),
                    "--speaker-encoder", str(CAMPPLUS),
                    "--noise-scale", "0.4",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={"SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
                     "PATH": __import__("os").environ.get("PATH", ""),
                     **env_base},
            )
            if result.returncode != 0:
                print(f"[失敗] test{index}（{sentence['lang']}）")
                tail = (result.stderr or result.stdout or "").strip().splitlines()[-6:]
                for line in tail:
                    print(f"    {line}")
                return 1
            produced = list(tmp_dir.glob("*.wav"))
            if not produced:
                print(f"[失敗] test{index} 沒有產出 WAV")
                return 1
            shutil.move(str(produced[0]), out_dir / f"{name}_test{index}.wav")
            shutil.rmtree(tmp_dir)
            print(f"[OK] test{index}（{sentence['lang']}）")

    print("\n[完成] 零樣本樣本已寫入 train\\ab\\zs_refA|B|C\\")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
