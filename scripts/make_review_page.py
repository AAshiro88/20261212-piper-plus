"""由 manifest.jsonl 產生離線試聽頁面（work\\review\\review.html）。

頁面功能：
  - 逐句播放 work\\wav2\\ 內已切好的 WAV（點一下就播該句）
  - 每句可標記「可用 / 不可用 / 跳過」，狀態存於瀏覽器 localStorage
  - 文字欄位可直接修改；NV 端點重辨文字與原稿不同時顯示「NV 文字」並可一鍵採用
  - 顯示 check_boundaries.py 的邊界檢查標記（句首句尾有未對應文字的語音等）
  - 顯示進度與統計，可匯出 review_result.json 供後續匯入專案分析

用法：
  .venv\\Scripts\\python.exe scripts\\make_review_page.py
  完成後用瀏覽器開啟 work\\review\\review.html（需本機 HTTP 伺服器，file:// 無法播放媒體）
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
MANIFEST_PATH = PROJECT_DIR / "work" / "wav2" / "manifest.jsonl"
NV_ASR_PATH = PROJECT_DIR / "work" / "asr" / "nv_whisper.jsonl"
BOUNDARY_PATH = PROJECT_DIR / "work" / "asr" / "boundary_check.json"
OUTPUT_PATH = PROJECT_DIR / "work" / "review" / "review.html"

STATUS_LABEL = {"pass": "pass", "flag": "flag", "reject": "reject"}

# 比對 NV 異文時忽略的標點與空白（NV 會在標點後加空格，不視為差異）
_STRIP_CHARS = " \u3000、，。．！？!?,.…‥「」『』（）()・"
_STRIP_TABLE = str.maketrans("", "", _STRIP_CHARS)


def load_jsonl_map(path: Path) -> dict:
    """讀 jsonl 為 {id: 列}；檔案不存在時回空 dict。"""
    if not path.is_file():
        return {}
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("id"):
                result[row["id"]] = row
    return result


def normalized(text: str) -> str:
    """去標點與空白後的字串，用於判斷兩份逐字稿是否實質不同。"""
    return (text or "").translate(_STRIP_TABLE)


def build_rows() -> list[dict]:
    rows = [
        json.loads(line)
        for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    nv_rows = load_jsonl_map(NV_ASR_PATH)
    boundary = {}
    if BOUNDARY_PATH.is_file():
        boundary = json.loads(BOUNDARY_PATH.read_text(encoding="utf-8"))
    items = []
    for row in rows:
        if row["status"] == "reject":
            continue  # 已排除，不進入試聽
        item = {
            "id": row["id"],
            "status": STATUS_LABEL[row["status"]],
            "file": row["file"],
            "start": row["start"],
            "end": row["end"],
            "dur": row["duration_s"],
            "text": row["text"],
            "peak": row.get("peak_dbfs") if row.get("peak_dbfs") is not None else "-",
            "energy": row.get("energy_std_db") if row.get("energy_std_db") is not None else "-",
            "nospeech": row.get("no_speech_prob"),
            "reasons": row.get("reasons", []),
        }
        # NV（NVIDIA 端點）重新辨識的文字：僅在與本機稿實質不同時帶入頁面
        nv_text = (nv_rows.get(row["id"]) or {}).get("text")
        if nv_text and normalized(nv_text) != normalized(row["text"]):
            item["nv_text"] = nv_text
        # 邊界自動檢查（check_boundaries.py）的標記
        flags = (boundary.get(row["id"]) or {}).get("flags") or []
        if flags:
            item["bflags"] = flags
        items.append(item)
    items.sort(key=lambda r: (r["file"], r["start"]))
    return items


def render(items: list[dict]) -> str:
    data = json.dumps(items, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<title>釘宮理恵語料試聽清單</title>
<style>
  :root {{ --ok:#1a7f37; --ng:#c1121f; --skip:#8a8a8a; }}
  body {{ font-family: "Microsoft JhengHei", sans-serif; margin: 0; background:#f6f7f9; color:#1f2328; }}
  header {{ position: sticky; top:0; background:#fff; border-bottom:1px solid #d8dee4; padding:12px 20px; z-index:5; }}
  h1 {{ font-size:18px; margin:0 0 6px; }}
  .bar {{ display:flex; gap:14px; flex-wrap:wrap; align-items:center; font-size:14px; }}
  .stat {{ background:#eef1f4; border-radius:6px; padding:4px 10px; }}
  button {{ cursor:pointer; border:1px solid #d8dee4; background:#fff; border-radius:6px; padding:4px 10px; font-size:13px; }}
  button:hover {{ background:#eef1f4; }}
  .primary {{ background:#1f6feb; color:#fff; border-color:#1f6feb; }}
  main {{ padding:16px 20px 60px; max-width:1100px; margin:0 auto; }}
  h2 {{ font-size:15px; margin:24px 0 8px; padding:6px 10px; background:#eef1f4; border-radius:6px; }}
  .row {{ display:flex; gap:10px; align-items:flex-start; background:#fff; border:1px solid #d8dee4;
          border-left:5px solid #d8dee4; border-radius:6px; padding:8px 10px; margin-bottom:6px; }}
  .row.pass {{ border-left-color: var(--ok); }}
  .row.flag {{ border-left-color: #d4a72c; }}
  .row.ok {{ background:#f0fff4; }}
  .row.ng {{ background:#fff5f5; }}
  .row.skip {{ opacity:.55; }}
  .meta {{ font-size:12px; color:#57606a; margin-bottom:3px; }}
  .text-slot {{ margin-top:2px; }}
  .text-input {{ width:100%; box-sizing:border-box; font-family:inherit; font-size:15px; line-height:1.5;
                 padding:4px 6px; border:1px solid #d8dee4; border-radius:4px; background:#fff; color:inherit; }}
  .text-input:focus {{ outline:2px solid #1f6feb; border-color:#1f6feb; }}
  .text-input.edited {{ background:#fffbea; border-color:#d4a72c; }}
  .orig {{ font-size:12px; color:#8a6d1a; margin-top:3px; }}
  .nv {{ font-size:12px; color:#0b5394; margin-top:3px; display:flex; align-items:center; gap:6px; }}
  .nv .adopt-nv {{ flex-shrink:0; font-size:12px; padding:1px 8px; }}
  .bflags {{ font-size:12px; color:#b35900; margin-top:3px; }}
  .reasons {{ font-size:12px; color:#8a6d1a; margin-top:3px; }}
  .controls {{ display:flex; gap:6px; flex-shrink:0; }}
  .controls button {{ min-width:56px; }}
  .mark-ok.on {{ background:var(--ok); color:#fff; border-color:var(--ok); }}
  .mark-ng.on {{ background:var(--ng); color:#fff; border-color:var(--ng); }}
  .mark-skip.on {{ background:var(--skip); color:#fff; border-color:var(--skip); }}
  .hint {{ font-size:13px; color:#57606a; background:#fffbea; border:1px solid #eac54f;
           border-radius:6px; padding:8px 12px; margin-bottom:14px; }}
</style>
</head>
<body>
<header>
  <h1>釘宮理恵語料試聽清單</h1>
  <div class="bar">
    <span class="stat" id="progress">已標記 0 / {len(items)}</span>
    <span class="stat" id="count-ok">可用 0</span>
    <span class="stat" id="count-ng">不可用 0</span>
    <span class="stat" id="count-skip">跳過 0</span>
    <span class="stat" id="count-text">文字已改 0</span>
    <span class="stat" id="count-nv">NV 異文 0</span>
    <button class="primary" id="exportBtn">匯出 review_result.json</button>
    <button id="resetBtn">清除全部標記</button>
    <button id="filterBtn">只顯示未標記</button>
  </div>
</header>
<main>
  <div class="hint">
    聽的時候判斷三件事：<b>1) 說話人是不是釘宮理恵本人</b>（旁白主持人是另一人，要標不可用）；
    <b>2) 有沒有 BGM／音效</b>（有的話會被學進音色）；<b>3) 文字與聲音是否相符</b>（逐字稿是機器聽寫，
    常有錯字、漏字、斷句錯誤）。文字欄位可直接修改，改過的會以黃底顯示並保留原稿，匯出時一併輸出。<br>
    <b>NV 文字</b>＝NVIDIA 免費端點（whisper-large-v3）重新辨識的結果，與原稿實質不同時才顯示；
    兩邊各有錯漏，<b>以你聽到的為準</b>，相符才按「採用 NV」。橘色 ✂ 為自動邊界檢查：句首／句尾有
    「有聲音但文字沒寫到」的段落或多餘靜音，聽的時候特別注意這些位置。
    標記與文字修改會存在瀏覽器，完成後按「匯出」把 JSON 存到 <code>work\\review\\</code> 資料夾。
  </div>
  <div id="list"></div>
</main>

<script>
const ITEMS = {data};
const KEY = "kugimiya_review_v1";
const TEXT_KEY = "kugimiya_review_text_v1";
let marks = JSON.parse(localStorage.getItem(KEY) || "{{}}");
let texts = JSON.parse(localStorage.getItem(TEXT_KEY) || "{{}}");
let onlyUnmarked = false;

function saveTexts() {{
  localStorage.setItem(TEXT_KEY, JSON.stringify(texts));
}}

function itemById(id) {{
  return ITEMS.find(x => x.id === id);
}}

function fileLabel(file) {{
  return file.length > 46 ? file.slice(0, 46) + "…" : file;
}}

function save() {{ localStorage.setItem(KEY, JSON.stringify(marks)); render(); }}

function mark(id, value) {{
  if (marks[id] === value) {{ delete marks[id]; }} else {{ marks[id] = value; }}
  save();
}}

function render() {{
  const list = document.getElementById("list");
  list.innerHTML = "";
  let currentFile = null;
  for (const item of ITEMS) {{
    const m = marks[item.id];
    if (onlyUnmarked && m) continue;

    if (item.file !== currentFile) {{
      currentFile = item.file;
      const h = document.createElement("h2");
      h.textContent = currentFile;
      list.appendChild(h);
    }}

    const row = document.createElement("div");
    row.className = "row " + item.status + (m ? " " + m : "");
    const reasons = (item.reasons || []).join("、");
    row.innerHTML = `
      <div style="flex:1">
        <div class="meta">${{item.id}} ｜ ${{item.start.toFixed(1)}}s → ${{item.end.toFixed(1)}}s
          ｜ ${{item.dur.toFixed(1)}}s ｜ 判定 ${{item.status}}
          ｜ peak ${{item.peak}} dB ｜ 能量動態 ${{item.energy}} dB
          ${{item.nospeech != null ? "｜ no_speech " + item.nospeech : ""}}</div>
        <div class="text-slot"></div>
        ${{reasons ? '<div class="reasons">⚠ ' + reasons + '</div>' : ''}}
      </div>
      <div class="controls">
        <button class="play" data-src="../wav2/${{item.id}}.wav">▶ 播放</button>
        <button class="mark-ok ${{m === 'ok' ? 'on' : ''}}" onclick="mark('${{item.id}}','ok')">可用</button>
        <button class="mark-ng ${{m === 'ng' ? 'on' : ''}}" onclick="mark('${{item.id}}','ng')">不可用</button>
        <button class="mark-skip ${{m === 'skip' ? 'on' : ''}}" onclick="mark('${{item.id}}','skip')">跳過</button>
      </div>`;
    const slot = row.querySelector(".text-slot");
    const input = document.createElement("input");
    input.className = "text-input";
    input.type = "text";
    input.dataset.id = item.id;
    input.value = (texts[item.id] !== undefined) ? texts[item.id] : item.text;
    const edited = (texts[item.id] !== undefined && texts[item.id] !== item.text);
    input.classList.toggle("edited", edited);
    const orig = document.createElement("div");
    orig.className = "orig";
    orig.textContent = "原稿：" + item.text;
    orig.hidden = !edited;
    slot.appendChild(input);
    slot.appendChild(orig);
    if (item.bflags) {{
      const bf = document.createElement("div");
      bf.className = "bflags";
      bf.textContent = "✂ 邊界檢查：" + item.bflags.join("、");
      slot.appendChild(bf);
    }}
    if (item.nv_text) {{
      const nv = document.createElement("div");
      nv.className = "nv";
      const label = document.createElement("span");
      label.textContent = "NV 文字：" + item.nv_text;
      nv.appendChild(label);
      const adopt = document.createElement("button");
      adopt.className = "adopt-nv";
      adopt.dataset.id = item.id;
      adopt.textContent = "採用 NV";
      nv.appendChild(adopt);
      slot.appendChild(nv);
    }}
    list.appendChild(row);
  }}

  updateCounts();

  document.querySelectorAll(".play").forEach(btn => {{
    btn.onclick = () => {{
      if (window._audio) {{ window._audio.pause(); }}
      window._audio = new Audio(btn.dataset.src);
      window._audio.play().catch(e => alert("無法播放：" + e.message));
    }};
  }});
}}

function updateCounts() {{
  let ok = 0, ng = 0, skip = 0, done = 0, editedText = 0, nvDiff = 0;
  for (const item of ITEMS) {{
    const m = marks[item.id];
    if (m === "ok") ok++; else if (m === "ng") ng++; else if (m === "skip") skip++;
    if (m) done++;
    if (texts[item.id] !== undefined && texts[item.id] !== item.text) editedText++;
    if (item.nv_text) nvDiff++;
  }}
  document.getElementById("progress").textContent = `已標記 ${{done}} / ${{ITEMS.length}}`;
  document.getElementById("count-ok").textContent = "可用 " + ok;
  document.getElementById("count-ng").textContent = "不可用 " + ng;
  document.getElementById("count-skip").textContent = "跳過 " + skip;
  document.getElementById("count-text").textContent = "文字已改 " + editedText;
  document.getElementById("count-nv").textContent = "NV 異文 " + nvDiff;
}}

document.getElementById("list").addEventListener("input", (e) => {{
  const target = e.target;
  if (!target.classList || !target.classList.contains("text-input")) return;
  const id = target.dataset.id;
  const item = itemById(id);
  if (!item) return;
  if (target.value === item.text) delete texts[id];
  else texts[id] = target.value;
  saveTexts();
  const edited = (texts[id] !== undefined);
  target.classList.toggle("edited", edited);
  const orig = target.parentElement.querySelector(".orig");
  if (orig) orig.hidden = !edited;
  updateCounts();
}});

document.getElementById("list").addEventListener("click", (e) => {{
  const btn = e.target.closest(".adopt-nv");
  if (!btn) return;
  const item = itemById(btn.dataset.id);
  if (!item || item.nv_text === undefined) return;
  const row = btn.closest(".row");
  const input = row ? row.querySelector(".text-input") : null;
  if (!input) return;
  input.value = item.nv_text;
  input.dispatchEvent(new Event("input", {{ bubbles: true }}));
}});

document.getElementById("exportBtn").onclick = () => {{
  const payload = {{
    generated_at: new Date().toISOString(),
    note: "使用者人工試聽標記；ok=可用 ng=不可用 skip=跳過；texts=人工修正後的文字（僅含與原稿不同者）",
    marks: marks,
    texts: texts,
  }};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: "application/json" }});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "review_result.json";
  a.click();
}};

document.getElementById("resetBtn").onclick = () => {{
  if (confirm("確定清除所有標記？")) {{ marks = {{}}; save(); }}
}};

document.getElementById("filterBtn").onclick = (e) => {{
  onlyUnmarked = !onlyUnmarked;
  e.target.textContent = onlyUnmarked ? "顯示全部" : "只顯示未標記";
  render();
}};

render();
</script>
</body>
</html>
"""


def main() -> int:
    items = build_rows()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render(items), encoding="utf-8")
    print(f"[完成] {OUTPUT_PATH}（{len(items)} 句）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
