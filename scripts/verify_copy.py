"""比對 voice\\ 原始檔與 work\\raw_copy 複本，確認複本完整且原檔未被改動。

用法：
  .venv\\Scripts\\python.exe scripts\\verify_copy.py
"""

import hashlib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_DIR / "voice"
DST_DIR = PROJECT_DIR / "work" / "raw_copy"


def sha256(path: Path) -> str:
    """計算檔案 SHA256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    src_files = sorted(p for p in SRC_DIR.iterdir() if p.is_file())
    dst_files = sorted(p for p in DST_DIR.iterdir() if p.is_file())
    print(f"voice={len(src_files)} raw_copy={len(dst_files)}")
    if len(src_files) != len(dst_files):
        print("[錯誤] 檔案數不一致")
        return 1

    ok = True
    for src, dst in zip(src_files, dst_files):
        same_name = src.name == dst.name
        same_size = src.stat().st_size == dst.stat().st_size
        same_hash = sha256(src) == sha256(dst)
        status = "OK" if (same_name and same_size and same_hash) else "MISMATCH"
        if status == "MISMATCH":
            ok = False
        print(
            f"[{status}] size={src.stat().st_size} "
            f"name_match={same_name} sha256_match={same_hash} file={src.name}"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
