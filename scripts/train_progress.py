r"""即時顯示 piper 訓練進度（讀 log，每數秒刷新）。

log 編碼陷阱：PowerShell 的 *>> 重導向寫 UTF-16LE，Add-Content 寫 ANSI（UTF-8 相容），
同一檔案混合兩種編碼 → 同時以兩種編碼解碼後合併掃描。

即時 epoch 來源：tqdm 的「Epoch N/M」會被 Python stderr 緩衝卡住（中途看不到），
改用每個 epoch 開頭都會出現的「[batch-info] step=N」換算：
  epoch ≈ step / (每 epoch 批次數 × 2)   # D:G 1:1，每批 2 個 optimizer step

用法：
  python train_progress.py [log 名稱] [刷新秒數]
  重新整理秒數 <= 0 表示只輸出一次（供腳本呼叫）。Ctrl+C 離開。
"""

from __future__ import annotations

import datetime as dt
import re
import sys
import time
from pathlib import Path

TRAIN_DIR = Path(r"D:\claudeFile\20261212-piper-plus\train")
STEP_RE = re.compile(r"\[batch-info\] step=(\d+)")
EPOCH_RE = re.compile(r"Epoch (\d+)/(\d+)")
START_RE = re.compile(r"run started (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
MAX_EPOCHS_RE = re.compile(r"max_epochs=(\d+)")


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def pick_log(name: str | None) -> Path:
    if name:
        return TRAIN_DIR / name
    candidates = sorted(TRAIN_DIR.glob("train*.log"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"[錯誤] {TRAIN_DIR} 下沒有 train*.log")
    return candidates[-1]


def read_mixed_encoding(log: Path) -> list[str]:
    """讀取混合編碼（UTF-16LE 重導向 + ANSI header）的 log，回傳所有可辨識的行。"""
    raw = log.read_bytes()
    texts = []
    null_ratio = raw.count(b"\x00") / max(len(raw), 1)
    if null_ratio > 0.1:
        # PowerShell *>> 寫的 UTF-16LE 主體
        texts.append(raw.decode("utf-16-le", errors="ignore"))
    # Add-Content 寫的 ANSI/UTF-8 header
    texts.append(raw.decode("utf-8", errors="ignore"))
    lines: list[str] = []
    for text in texts:
        lines.extend(text.splitlines())
    return lines


def last_int(lines: list[str], pattern: re.Pattern[str]) -> int | None:
    for line in reversed(lines):
        match = pattern.search(line)
        if match:
            return int(match.group(1))
    return None


def snapshot(log: Path) -> str:
    lines = read_mixed_encoding(log)
    out = [f"=== 訓練進度：{log.name} ==="]

    mtime = dt.datetime.fromtimestamp(log.stat().st_mtime)
    age = int((dt.datetime.now() - mtime).total_seconds())
    out.append(f"log 更新：{mtime:%H:%M:%S}（{age} 秒前）" + ("，⚠ 超過 60 秒沒更新" if age > 60 else ""))

    max_epochs = last_int(lines, MAX_EPOCHS_RE)
    step = last_int(lines, STEP_RE)
    # 每個 epoch 的第一個批次都會寫一行 [batch-info]（batch_idx=0），
    # 數行數即已開始的 epoch 數（比 tqdm 可靠：tqdm 輸出被緩衝，中途看不到）
    epoch_started = sum(1 for line in lines if STEP_RE.search(line) and "batch_idx=0" in line)
    current_epoch = max(epoch_started - 1, 0)

    epoch = None
    total = None
    for line in reversed(lines):
        match = EPOCH_RE.search(line)
        if match:
            epoch, total = int(match.group(1)), int(match.group(2))
            break
    if epoch is None and epoch_started:
        epoch = current_epoch
        total = max_epochs

    if epoch is not None:
        total_shown = total if total is not None else (max_epochs if max_epochs else "?")
        out.append(f"目前 Epoch：{epoch} / {total_shown}（{100.0 * epoch / max(total_shown if isinstance(total_shown, int) else epoch, 1):.0f}%）")

    started = None
    for line in lines:
        match = START_RE.search(line)
        if match:
            started = dt.datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S")
    if started and epoch is not None and total:
        elapsed = (dt.datetime.now() - started).total_seconds()
        per_epoch = elapsed / max(epoch + 1, 1)
        out.append(f"已跑 {elapsed / 60:.0f} 分鐘，平均 {per_epoch:.0f} 秒/epoch")
        out.append(f"預估剩餘：約 {per_epoch * (total - epoch) / 60:.0f} 分鐘")

    if step is not None:
        out.append(f"最新 step：{step}")

    recent = [line for line in lines[-40:] if line.strip()][-3:]
    for line in recent:
        out.append(f"  | {line[:90]}")
    return "\n".join(out)


def main() -> int:
    reconfigure_stdout()
    name = sys.argv[1] if len(sys.argv) > 1 else None
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
    log = pick_log(name if name and name.endswith(".log") else name)
    if interval <= 0:
        # 單次輸出（供腳本/Agent 呼叫）
        print(snapshot(log))
        return 0
    while True:
        try:
            print("\x1b[2J\x1b[H", end="")  # 清畫面
            print(snapshot(log))
        except KeyboardInterrupt:
            return 0
        except Exception as error:  # noqa: BLE001 - 讀檔失敗（如正在寫入）下次重試
            print(f"[讀取失敗，{interval:.0f} 秒後重試] {error}")
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())
