# /// script
# requires-python = ">=3.10"
# dependencies = ["markdown"]
# ///
"""Render content/CV.canvas as a one-page A4 PDF (content/CV.pdf).

The canvas is turned into a two-column HTML page and printed with headless
Google Chrome. Canvas nodes left of x=240 form the left column, the rest the
right one; nodes that share the same top edge (y) sit side by side.

Usage:  uv run scripts/cv2pdf.py            (or: python3 scripts/cv2pdf.py)
        uv run scripts/cv2pdf.py --html out.html   # also keep the HTML
        uv run scripts/cv2pdf.py --accent "#284b63" --tint "#eef2f5"   # other colours
"""

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
from itertools import groupby
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
CANVAS = ROOT / "content" / "CV.canvas"
PDF = ROOT / "content" / "CV.pdf"
PHOTO = Path(__file__).resolve().parent / "cv-photo.jpg"

CSS = """
@page { size: A4; margin: 10mm 12mm; }
body { font-family: 'Helvetica Neue', Arial, sans-serif; font-size: 9pt; color:#222; line-height:1.37; margin:0; }
h1.name { font-size: 20pt; margin:0 0 2px; }
.header { display:flex; justify-content:space-between; align-items:center; border-bottom: 2px solid ACCENT; padding-bottom:6px; margin-bottom:8px; }
.photo { width:20mm; height:20mm; border-radius:50%; object-fit:cover; }
.header p { margin:0; }
h2 { font-size: 11pt; color:ACCENT; border-bottom:1px solid #ccd; margin:9px 0 4px; padding-bottom:2px; }
a { color:LINK; text-decoration:none; }
ul { margin:2px 0; padding-left:14px; } li { margin-bottom:3px; }
p { margin:3px 0; }
table { border-collapse:collapse; width:100%; font-size:8.6pt; }
th { text-align:left; background:TINT; padding:2px 4px; }
td { padding:3px 4px; border-bottom:1px solid #e3e3e3; vertical-align:top; }
td:first-child { white-space:nowrap; }
.grid { display:grid; grid-template-columns: 690fr 470fr; column-gap: 16px; }
.row { display:grid; column-gap: 12px; }
.node { break-inside: avoid; }
.footer { font-size:7.5pt; color:#666; margin-top:10px; }
"""


def md(text: str) -> str:
    return markdown.markdown(text, extensions=["tables", "nl2br"])


def box(node: dict) -> str:
    return f'<div class="node">{md(node["text"])}</div>'


def column(nodes: list[dict]) -> str:
    parts = []
    for _, row in groupby(nodes, key=lambda n: n["y"]):
        row = sorted(row, key=lambda n: n["x"])
        if len(row) == 1:
            parts.append(box(row[0]))
        else:
            cols = " ".join(f'{n["width"]}fr' for n in row)
            parts.append(f'<div class="row" style="grid-template-columns:{cols}">{"".join(map(box, row))}</div>')
    return "".join(parts)


def build_html(canvas: Path, accent: str = "#c4570a", tint: str = "#fdf0e6", link: str = "#284b63") -> str:
    css = CSS.replace("ACCENT", accent).replace("TINT", tint).replace("LINK", link)
    nodes = [n for n in json.loads(canvas.read_text())["nodes"] if n["type"] == "text"]
    nodes.sort(key=lambda n: (n["y"], n["x"]))
    header = [n for n in nodes if n["width"] >= 1000]
    footer = [n for n in nodes if "authorize" in n["text"]]
    rest = [n for n in nodes if n not in header + footer]
    left = [n for n in rest if n["x"] < 240]
    right = [n for n in rest if n["x"] >= 240]
    photo = base64.b64encode(PHOTO.read_bytes()).decode()

    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Giulio Benedini – CV</title>
<style>{css}</style></head><body>
<div class="header"><div><h1 class="name">Giulio Benedini</h1>{"".join(md(n["text"]) for n in header)}</div><img class="photo" src="data:image/jpeg;base64,{photo}"></div>
<div class="grid"><div>{column(left)}</div><div>{column(right)}</div></div>
<div class="footer">{"".join(md(n["text"]) for n in footer)}</div>
</body></html>"""

    # The upcoming PineIR paper is listed as 2026 in the canvas; show it as "soon".
    return re.sub(r"<td>2026</td>(\s*<td></td>\s*<td></td>\s*<td>PineIR)", r"<td>soon</td>\1", html)


def find_chrome() -> str:
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if path := shutil.which(name):
            return path
    sys.exit("No Chrome/Chromium found on PATH.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--canvas", type=Path, default=CANVAS)
    parser.add_argument("--out", type=Path, default=PDF)
    parser.add_argument("--html", type=Path, help="also write the intermediate HTML here")
    parser.add_argument("--accent", default="#c4570a", help="accent colour for headings and rules")
    parser.add_argument("--tint", default="#fdf0e6", help="background of table headers")
    parser.add_argument("--link", default="#284b63", help="link colour (stays blue unless set)")
    args = parser.parse_args()

    html = build_html(args.canvas, args.accent, args.tint, args.link)
    if args.html:
        args.html.write_text(html)

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "cv.html"
        pdf = Path(tmp) / "cv.pdf"
        src.write_text(html)
        subprocess.run(
            [find_chrome(), "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", src.as_uri()],
            check=True,
            capture_output=True,
        )
        pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes()))
        if pages != 1:
            sys.exit(f"CV is {pages} pages, not 1: {args.out} left unchanged. Trim content or tweak CSS.")
        shutil.copy(pdf, args.out)
    print(f"Wrote {args.out} (1 page)")


if __name__ == "__main__":
    main()
