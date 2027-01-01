#!/usr/bin/env python3
"""
Lightweight frontend asset optimizer & bundle report for MediGuard AI (Day 11).
Copies HTML/JS/assets to frontend/dist/ and minifies CSS files without external npm deps.

Usage:
    python3 frontend/build_assets.py
"""

import re
import shutil
import subprocess
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent
DIST_DIR = FRONTEND_DIR / "dist"


def minify_css(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{}:;,>+~])\s*", r"\1", css)
    css = css.replace(";}", "}")
    return css.strip()


def build():
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    total_orig = 0
    total_dist = 0
    node_bin = shutil.which("node")

    for src in sorted(FRONTEND_DIR.iterdir()):
        if not src.is_file() or src.name == "build_assets.py" or src.name.endswith(".bak"):
            continue
        dst = DIST_DIR / src.name
        orig_size = src.stat().st_size
        total_orig += orig_size

        if src.suffix == ".css":
            minified = minify_css(src.read_text(encoding="utf-8"))
            dst.write_text(minified, encoding="utf-8")
            dist_size = dst.stat().st_size
            print(f"CSS  {src.name:28s} {orig_size:8d} B -> {dist_size:8d} B")
        else:
            if src.suffix == ".js" and node_bin:
                res = subprocess.run([node_bin, "--check", str(src)], capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(f"JS syntax check failed for {src.name}: {res.stderr}")
            shutil.copy2(src, dst)
            dist_size = dst.stat().st_size
            print(f"FILE {src.name:28s} {orig_size:8d} B")

        total_dist += dist_size

    saved = total_orig - total_dist
    pct = (saved / total_orig * 100) if total_orig else 0
    print(f"\n✅ Built frontend/dist/: {total_orig:,} B -> {total_dist:,} B (saved {saved:,} B / {pct:.1f}%)")


if __name__ == "__main__":
    build()
