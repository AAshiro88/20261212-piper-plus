"""把 manifest.jsonl 轉成人工試聽清單（Markdown）。

輸出 work\\review\\試聽清單.md：依來源檔案與時間排序，標示 pass / flag、
品質指標與文字，方便逐句試聽後回填「可用 / 不可用」。

用法：
  .venv\\Scripts\\python.exe scripts\\make_review_list.py
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
MANIFEST_PATH = PROJECT_DIR / "work" / "wav" / "manifest.jsonl"
OUTPUT_PATH = PROJECT_DIR / "work" / "review" / "試聽清單.md"

STATUS_LABEL = {"pass": "✅ pass", "flag": "⚠️ flag", "reject": "❌ reject"}


def main() -> int:
    rows = [
        json.loads(line)
        for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["file"]].append(row)

    lines: list[str] = []
    lines.append("# 語料試聽清單")
    lines.append("")
    lines.append("產生時間：由 `scripts/make_review_list.py` 自動產生。")
    lines.append("判讀方式：在來源檔案中跳到「起」的時間點試聽，確認兩件事——")
    lines.append("1. **說話人是不是釘宮理恵本人**（旁白主持人為另一人，必須排除）；")
    lines.append("2. **有無 BGM／音效**（有的話會被學進音色）。")
    lines.append("")
    lines.append("| 判定 | 意義 |")
    lines.append("|---|---|")
    lines.append("| ✅ pass | 無触发任何品質警戒（時長 1–10s、峰值 ≥ -40 dBFS、能量動態 ≥ 6 dB、無溢位、非語音嫌疑低） |")
    lines.append("| ⚠️ flag | 可用但需人工確認（疑似 BGM／疑似非語音／原始溢位） |")
    lines.append("| ❌ reject | 直接排除（過短、過長、過小聲） |")
    lines.append("")

    totals = defaultdict(lambda: [0, 0.0])
    for row in rows:
        totals[row["status"]][0] += 1
        totals[row["status"]][1] += row["duration_s"]
    lines.append("## 統計")
    lines.append("")
    lines.append("| 判定 | 句數 | 時長 |")
    lines.append("|---|---|---|")
    for key in ("pass", "flag", "reject"):
        count, dur = totals[key]
        lines.append(f"| {STATUS_LABEL[key]} | {count} | {dur / 60:.2f} 分鐘 |")
    lines.append("")

    for file_name in sorted(grouped):
        items = sorted(grouped[file_name], key=lambda r: r["start"])
        file_dur = sum(i["duration_s"] for i in items)
        lines.append(f"## {file_name}")
        lines.append("")
        lines.append(f"共 {len(items)} 句、{file_dur / 60:.2f} 分鐘")
        lines.append("")
        lines.append("| # | 判定 | 起 | 迄 | 時長 | 峰值 | 能量動態 | 文字 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for row in items:
            text = row["text"].replace("|", "\\|")
            peak = row.get("peak_dbfs", "-")
            energy = row.get("energy_std_db", "-")
            lines.append(
                f"| {row['id'] or '-'} | {STATUS_LABEL[row['status']]} "
                f"| {row['start']:.1f}s | {row['end']:.1f}s | {row['duration_s']:.1f}s "
                f"| {peak} | {energy} | {text} |"
            )
        lines.append("")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"[完成] {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
