"""掃描 train\\ab\\ 下的 A/B 試聽 WAV，產生對照試聽頁 ab_review.html。

頁面：每列一句固定測試句（test1–3 中文、test4–6 日文），每個版本一顆播放鍵，
另有「依序播放」把同一句的所有版本連續播完，方便直接比較。

用法：
  D:\\claudeFile\\20261212-piper-plus\\.venv\\Scripts\\python.exe scripts\\make_ab_page.py
  需以本機 HTTP 伺服器開啟（file:// 會被瀏覽器擋媒體），例如：
  python -m http.server 8765 --bind 127.0.0.1 --directory train\\ab
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
AB_DIR = PROJECT_DIR / "train" / "ab"
SENTENCES_PATH = PROJECT_DIR / "train" / "test_sentences.json"
OUTPUT_PATH = AB_DIR / "ab_review.html"

TEST_RE = re.compile(r"_test(\d+)\.wav$")


def reconfigure_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


ZS_LABELS = {
    "zs_refA": "零樣本-參考A（氣勢）",
    "zs_refB": "零樣本-參考B（中性）",
    "zs_refC": "零樣本-參考C（輕柔）",
}


def version_label(folder: str) -> str:
    if folder == "baseline_tsukuyomi":
        return "原版 tsukuyomi"
    if folder in ZS_LABELS:
        return ZS_LABELS[folder]
    match = re.fullmatch(r"base_epoch(\d+)_nounify", folder)
    if match:
        return f"二次訓練 {match.group(1)}（未統一）"
    match = re.fullmatch(r"base_epoch(\d+)", folder)
    if match:
        return f"二次訓練 {match.group(1)}"
    match = re.fullmatch(r"epoch(\d+)", folder)
    if match:
        return f"一次訓練 {match.group(1)}"
    return folder


def version_sort_key(folder: str) -> tuple[int, int, str]:
    if folder == "baseline_tsukuyomi":
        return (0, 0, folder)
    if folder in ZS_LABELS:
        return (1, list(ZS_LABELS).index(folder), folder)
    match = re.fullmatch(r"base_epoch(\d+)_nounify", folder)
    if match:
        return (2, int(match.group(1)), folder)
    match = re.fullmatch(r"base_epoch(\d+)", folder)
    if match:
        return (2, int(match.group(1)), folder)
    match = re.fullmatch(r"epoch(\d+)", folder)
    if match:
        return (3, int(match.group(1)), folder)
    return (4, 0, folder)


def collect_versions() -> list[dict]:
    versions = []
    for folder in AB_DIR.iterdir():
        if not folder.is_dir():
            continue
        wavs: dict[int, str] = {}
        for wav in folder.glob("*.wav"):
            match = TEST_RE.search(wav.name)
            if match:
                wavs[int(match.group(1))] = wav.name
        if wavs:
            versions.append(
                {
                    "folder": folder.name,
                    "label": version_label(folder.name),
                    "wavs": wavs,
                }
            )
    versions.sort(key=lambda v: version_sort_key(v["folder"]))
    return versions


def render(sentences: list[dict], versions: list[dict]) -> str:
    data = json.dumps({"sentences": sentences, "versions": versions}, ensure_ascii=False)
    # 用替換而非 % 格式化：CSS 內含大量 % 字元
    return TEMPLATE.replace("__DATA__", data)


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<title>A/B 試聽 — tsukuyomi → 釘宮微調</title>
<style>
  body { font-family: "Microsoft JhengHei", sans-serif; margin: 0; background:#f6f7f9; color:#1f2328; }
  header { position: sticky; top:0; background:#fff; border-bottom:1px solid #d8dee4; padding:12px 20px; z-index:5; }
  h1 { font-size:18px; margin:0 0 6px; }
  .note { font-size:13px; color:#57606a; }
  main { padding:16px 20px 60px; max-width:1200px; margin:0 auto; }
  table { border-collapse: collapse; width: 100%; background:#fff; }
  th, td { border:1px solid #d8dee4; padding:8px 10px; text-align:left; vertical-align:top; }
  th { background:#eef1f4; font-size:13px; }
  th.nowplaying { background:#1f6feb; color:#fff; }
  td.sentence { font-size:15px; min-width:260px; }
  .lang { display:inline-block; font-size:11px; border-radius:4px; padding:1px 6px; margin-right:6px;
          background:#eef1f4; color:#57606a; }
  .lang.zh { background:#e8f0fe; color:#1a55b8; }
  .lang.ja { background:#fde8e8; color:#b8252f; }
  button { cursor:pointer; border:1px solid #d8dee4; background:#fff; border-radius:6px;
           padding:4px 10px; font-size:13px; }
  button:hover { background:#eef1f4; }
  button.on { background:#1f6feb; color:#fff; border-color:#1f6feb; }
  button.seq { white-space: nowrap; }
  .playing .playbtn { background:#1f6feb; color:#fff; border-color:#1f6feb; }
  .seqhint { font-size:12px; color:#57606a; margin: 4px 0 0; }
</style>
</head>
<body>
<header>
  <h1>A/B 試聽 — tsukuyomi（改版前） vs 微調各階段</h1>
  <div class="note">test1–3 為中文、test4–6 為日文（規格書固定測試句）。
  點各版本的 ▶ 直接聽；或用每列右側的「▶ 依序播放」從原版一路聽到 epoch 499，
  目前播放中的欄位會亮起來。判斷：音色像不像、中文可懂度、有無電音破音。</div>
</header>
<main>
  <table id="tbl"></table>
  <div class="seqhint">播完目前檔案會自動跳下一個版本；再點一次同一顆鍵可停止。</div>
</main>

<script>
const DATA = __DATA__;
let currentAudio = null;
let currentBtn = null;

function stopAll() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null; }
  if (currentBtn) { currentBtn.classList.remove("on"); currentBtn = null; }
  document.querySelectorAll("th.nowplaying").forEach(th => th.classList.remove("nowplaying"));
}

function playOne(key, src, btn, thId) {
  stopAll();
  const audio = new Audio(src);
  currentAudio = audio;
  currentBtn = btn;
  btn.classList.add("on");
  const th = document.getElementById(thId);
  if (th) th.classList.add("nowplaying");
  audio.onended = () => { stopAll(); };
  audio.play().catch(e => alert("無法播放：" + e.message));
}

function playSequence(rowIdx) {
  const sentence = DATA.sentences[rowIdx];
  const key = sentence.key;
  const chain = [];
  for (const v of DATA.versions) {
    const file = v.wavs[key];
    if (file) chain.push({ v: v.folder, file: file });
  }
  if (!chain.length) return;
  let i = 0;
  const btns = [...document.querySelectorAll('.playbtn[data-row="' + rowIdx + '"]')];
  function next() {
    if (i >= chain.length) { stopAll(); return; }
    const item = chain[i];
    const btn = btns.find(b => b.dataset.folder === item.v);
    playOne(key, item.v + "/" + item.file, btn, "th-" + item.v);
    i++;
    currentAudio.onended = next;
  }
  stopAll();
  next();
}

(function build() {
  const tbl = document.getElementById("tbl");
  const head = document.createElement("tr");
  head.appendChild(document.createElement("th")).textContent = "測試句";
  for (const v of DATA.versions) {
    const th = document.createElement("th");
    th.id = "th-" + v.folder;
    th.textContent = v.label;
    head.appendChild(th);
  }
  const thSeq = document.createElement("th");
  thSeq.textContent = "比較";
  head.appendChild(thSeq);
  tbl.appendChild(head);

  DATA.sentences.forEach((sentence, rowIdx) => {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.className = "sentence";
    const lang = document.createElement("span");
    lang.className = "lang " + sentence.lang;
    lang.textContent = sentence.lang.toUpperCase();
    td.appendChild(lang);
    td.appendChild(document.createTextNode(sentence.text));
    tr.appendChild(td);

    for (const v of DATA.versions) {
      const cell = document.createElement("td");
      const file = v.wavs[sentence.key];
      if (file) {
        const btn = document.createElement("button");
        btn.className = "playbtn";
        btn.dataset.row = rowIdx;
        btn.dataset.folder = v.folder;
        btn.textContent = "▶ 播放";
        btn.onclick = () => {
          if (currentBtn === btn) { stopAll(); return; }
          playOne(sentence.key, v.folder + "/" + file, btn, "th-" + v.folder);
        };
        cell.appendChild(btn);
      } else {
        cell.textContent = "-";
      }
      tr.appendChild(cell);
    }

    const seqCell = document.createElement("td");
    const seqBtn = document.createElement("button");
    seqBtn.className = "seq";
    seqBtn.textContent = "▶ 依序播放";
    seqBtn.onclick = () => playSequence(rowIdx);
    seqCell.appendChild(seqBtn);
    tr.appendChild(seqCell);

    tbl.appendChild(tr);
  });
})();
</script>
</body>
</html>
"""


def main() -> int:
    reconfigure_stdout()
    if not AB_DIR.is_dir():
        print(f"[錯誤] 找不到 {AB_DIR}，請先跑 train\\run_ab.bat")
        return 1
    sentences = json.loads(SENTENCES_PATH.read_text(encoding="utf-8"))
    for index, sentence in enumerate(sentences, 1):
        sentence["key"] = index  # 對應 *_testN.wav 的 N
    versions = collect_versions()
    if not versions:
        print(f"[錯誤] {AB_DIR} 下沒有任何 *_testN.wav")
        return 1

    OUTPUT_PATH.write_text(render(sentences, versions), encoding="utf-8")
    print(f"[完成] {OUTPUT_PATH}")
    print(f"[版本] {[v['folder'] for v in versions]}")
    print("[啟動] python -m http.server 8765 --bind 127.0.0.1 --directory train\\ab")
    print("[網址] http://127.0.0.1:8765/ab_review.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
