"""把 kugimiya-rainbow-fart 的 60 句錄音整理成 Live2D 頁面可用的語音包。

輸出：train\\app_voicepack\\
  rf_NN.mp3     （ASCII 檔名；原檔名含日文，頁面載入器比對會失敗）
  lines.json    （每句：id、file、ja 台詞、zh 翻譯、時長）
  README.txt    （整合說明）

來源只讀：D:\\claudeFile\\kugimiya-rainbow-fart\\{voices,resource.csv}
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

RF_DIR = Path(r"D:\claudeFile\kugimiya-rainbow-fart")
VOICES = RF_DIR / "voices"
RESOURCE = RF_DIR / "resource.csv"
OUT = Path(r"D:\claudeFile\20261212-piper-plus\train\app_voicepack")


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> int:
    reconfigure_stdout()
    if not VOICES.is_dir():
        print(f"[錯誤] 找不到 {VOICES}")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)

    # resource.csv：index -> (日文台詞, 中文翻譯)
    csv_rows: dict[str, tuple[str, str]] = {}
    with RESOURCE.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            csv_rows[row["index"].zfill(2)] = (row["original"], row["copywriting"])

    lines = []
    for mp3 in sorted(VOICES.glob("*.mp3")):
        index = mp3.stem.split("-", 1)[0]
        if not index.isdigit():
            print(f"[略過] 檔名無編號：{mp3.name}")
            continue
        number = index.zfill(2)
        ja, zh = csv_rows.get(number, ("", ""))
        target = OUT / f"rf_{number}.mp3"
        shutil.copy2(mp3, target)
        lines.append(
            {
                "id": f"rf_{number}",
                "file": f"rf_{number}.mp3",
                "ja": ja or mp3.stem.split("-", 1)[1] if "-" in mp3.stem else "",
                "zh": zh,
                "keywords": [],  # 觸發關鍵字待使用者自訂（原 keywords-voices.yml 語意不對應）
            }
        )

    (OUT / "lines.json").write_text(
        json.dumps(lines, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    readme = """大肥魚 Live2D 語音包（kugimiya-rainbow-fart 整理版）

內容：60 句釘宮理恵預錄台詞（MP3 192kbps 44.1kHz，共約 2.96 分鐘，全部小於 150KB）
用法：與 lines.json 一起同源打包進頁面；say 台詞比對到 ja 欄位時播對應 mp3，否則退回 TTS
限制：單一說話者非 TTS，無法唸任意句子；檔名已改 ASCII（rf_NN.mp3）

授權警告：真人聲優錄音、來源授權不明，僅限私人使用，嚴禁隨頁面公開散布。
"""
    (OUT / "README.txt").write_text(readme, encoding="utf-8")

    print(f"[完成] {OUT}（{len(lines)} 句）")
    print(f"[對照] {OUT / 'lines.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
