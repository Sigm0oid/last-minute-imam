"""Creates Thursday newsletter drafts in Buttondown (you review and send them).

  python -m pipeline.newsletter --changed changed.txt

Two drafts per run:
  1. Public: links to the new khutbahs on the site.
  2. Supporters: same, plus signed PDF links (full + short). In Buttondown,
     send this one only to subscribers tagged "supporter" or "masjid".

Needs BUTTONDOWN_API_KEY and PDF_SIGNING_SECRET. Without the API key it prints
the emails instead.
"""

from __future__ import annotations

import argparse
import os
import pathlib

from pipeline import assemble
from pipeline import config as cfg
from pipeline import signing

API = "https://api.buttondown.com/v1/emails"


def _items(paths: list[pathlib.Path]) -> list[tuple[str, dict]]:
  items = []
  for p in paths:
    if not p.exists():
      continue
    fm, _ = assemble.parse_frontmatter(p.read_text(encoding="utf-8"))
    if not fm.get("draft"):
      items.append((p.stem, fm))
  return items


def bodies(conf: cfg.Config, items: list[tuple[str, dict]], secret: str) -> tuple[str, str]:
  intro = "Assalamu alaikum,\n\nHere are this week's khutbah scripts, ready for Friday.\n"
  public, supporter = [intro], [intro]
  for slug, fm in items:
    link = f"{conf.site_url}/khutbah/{slug}/"
    block = (f"\n## {fm['title']}\n\n{fm.get('summary', '')}\n\n"
             f"From a khutbah by {fm.get('speaker', '')}. [Read it on the site]({link})\n")
    public.append(block)
    extra = ""
    if secret:
      full = signing.pdf_url(conf.site_url, slug, "full", conf.pdf_link_days, secret)
      short = signing.pdf_url(conf.site_url, slug, "short", conf.pdf_link_days, secret)
      extra = f"\nPDF: [full version]({full}) · [short version]({short})\n"
    supporter.append(block + extra)
  outro = ("\nPlease read the Arabic once before you deliver it.\n\n"
           "JazakumAllahu khayran for your support.\n")
  return "".join(public) + outro, "".join(supporter) + outro


def create_draft(api_key: str, subject: str, body: str) -> None:
  import requests  # pylint: disable=g-import-not-at-top

  resp = requests.post(
      API, headers={"Authorization": f"Token {api_key}"},
      json={"subject": subject, "body": body, "status": "draft"}, timeout=30,
  )
  if resp.status_code >= 300:
    raise RuntimeError(f"Buttondown draft failed: {resp.status_code} {resp.text[:300]}")
  print(f"Created Buttondown draft: {subject}")


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--changed", type=pathlib.Path, required=True)
  args = ap.parse_args()
  names = [pathlib.Path(l.strip()).name for l in args.changed.read_text().splitlines() if l.strip()]
  items = _items([cfg.CONTENT_FULL / n for n in names if n.endswith(".md")])
  if not items:
    print("No new khutbahs, no newsletter.")
    return
  conf = cfg.load_config()
  public, supporter = bodies(conf, items, os.environ.get("PDF_SIGNING_SECRET", ""))
  topics = " · ".join(fm["topic"] for _, fm in items)
  key = os.environ.get("BUTTONDOWN_API_KEY")
  if not key:
    print(public, "\n\n-----\n\n", supporter)
    return
  create_draft(key, f"This week's khutbah: {topics}", public)
  create_draft(key, f"[Supporters] This week's khutbah + PDF: {topics}", supporter)


if __name__ == "__main__":
  main()
