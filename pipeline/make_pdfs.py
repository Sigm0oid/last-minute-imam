"""Builds print-ready PDFs (full + short) with WeasyPrint.

  python -m pipeline.make_pdfs --out build/pdf                  # all khutbahs
  python -m pipeline.make_pdfs --out build/pdf --changed c.txt  # only files listed in c.txt

Needs the Amiri and Noto fonts installed (the deploy workflow does this).
"""

from __future__ import annotations

import argparse
import html
import pathlib
import re

from pipeline import assemble
from pipeline import config as cfg
from pipeline import quran

CSS = """
@page { size: A4; margin: 18mm 16mm; @bottom-center { content: counter(page); font-size: 9pt; color: #888; } }
body { font-family: 'Noto Sans', 'Amiri', sans-serif; font-size: 13pt; line-height: 1.55; color: #111; }
h1 { font-size: 18pt; margin: 0 0 4pt; }
.meta { color: #555; font-size: 10pt; margin-bottom: 14pt; }
h2 { font-size: 15pt; border-bottom: 1px solid #ccc; padding-bottom: 2pt; margin-top: 16pt; }
h2.second { page-break-before: always; }
h3 { font-size: 13pt; color: #0b5d4b; margin: 12pt 0 4pt; }
ul { margin: 0; padding-left: 16pt; }
li { margin: 3pt 0; }
li.ar { direction: rtl; text-align: right; font-family: 'Amiri', serif; font-size: 16pt; line-height: 1.9; }
.foot { margin-top: 18pt; font-size: 8.5pt; color: #777; }
"""


def _first_strong_is_arabic(text: str) -> bool:
  for ch in text:
    if quran.ARABIC_RE.match(ch):
      return True
    if ch.isascii() and ch.isalpha():
      return False
  return False


def to_html(md_text: str) -> str:
  import markdown  # pylint: disable=g-import-not-at-top

  fm, body = assemble.parse_frontmatter(md_text)
  inner = markdown.markdown(body)

  def _li(m: re.Match) -> str:
    content = m.group(1)
    plain = re.sub(r"<[^>]+>", "", content)
    if _first_strong_is_arabic(plain):
      return f'<li class="ar" dir="rtl">{content}</li>'
    return f'<li dir="auto">{content}</li>'

  inner = re.sub(r"<li>(.*?)</li>", _li, inner, flags=re.S)
  inner = inner.replace("<h2>Second khutbah</h2>", '<h2 class="second">Second khutbah</h2>')
  title = html.escape(fm.get("title", ""))
  label = "Short version · " if fm.get("version") == "short" else ""
  meta = html.escape(f"{label}From a khutbah by {fm.get('speaker', '')} ({fm.get('channel', '')})")
  foot = html.escape(
      f"Written in our own words from the original talk: {fm.get('videoUrl', '')}. "
      "Quran text from Quran.com. Please check before delivering."
  )
  return (f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head>"
          f"<body><h1>{title}</h1><div class='meta'>{meta}</div>{inner}"
          f"<div class='foot'>{foot}</div></body></html>")


def build(paths: list[pathlib.Path], out_dir: pathlib.Path) -> list[pathlib.Path]:
  from weasyprint import HTML  # pylint: disable=g-import-not-at-top

  out_dir.mkdir(parents=True, exist_ok=True)
  written = []
  for p in paths:
    slug = p.stem
    for version, src in (("full", cfg.CONTENT_FULL / p.name), ("short", cfg.CONTENT_SHORT / p.name)):
      if not src.exists():
        continue
      fm, _ = assemble.parse_frontmatter(src.read_text(encoding="utf-8"))
      if fm.get("draft"):
        continue
      name = f"{slug}.short.pdf" if version == "short" else f"{slug}.pdf"
      target = out_dir / name
      HTML(string=to_html(src.read_text(encoding="utf-8"))).write_pdf(target)
      written.append(target)
      print(f"PDF {target}")
  return written


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("build/pdf"))
  ap.add_argument("--changed", type=pathlib.Path,
                  help="File with one content path per line (from git diff).")
  args = ap.parse_args()
  if args.changed:
    names = {pathlib.Path(l.strip()).name for l in args.changed.read_text().splitlines() if l.strip()}
    paths = [cfg.CONTENT_FULL / n for n in sorted(names) if n.endswith(".md")]
  else:
    paths = sorted(cfg.CONTENT_FULL.glob("*.md"))
  build(paths, args.out)


if __name__ == "__main__":
  main()
