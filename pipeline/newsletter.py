"""Creates a Thursday newsletter draft in Buttondown (you review and send it).

  python -m pipeline.newsletter --changed changed.txt

Needs BUTTONDOWN_API_KEY. Without the API key it prints the email instead.
"""

from __future__ import annotations

import argparse
import os
import pathlib

from pipeline import assemble
from pipeline import config as cfg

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


def body(conf: cfg.Config, items: list[tuple[str, dict]]) -> str:
  parts = ["Assalamu alaikum,\n\nHere are this week's khutbah scripts, ready for Friday.\n"]
  for slug, fm in items:
    link = f"{conf.site_url}/khutbah/{slug}/"
    parts.append(
        f"\n## {fm['title']}\n\n{fm.get('summary', '')}\n\n"
        f"From a khutbah by {fm.get('speaker', '')}. [Read it on the site]({link})\n"
    )
  parts.append(
      "\nPlease read the Arabic once before you deliver it.\n\n"
      "JazakumAllahu khayran for your support.\n"
  )
  return "".join(parts)


def create_draft(api_key: str, subject: str, content: str) -> None:
  import requests  # pylint: disable=g-import-not-at-top

  resp = requests.post(
      API, headers={"Authorization": f"Token {api_key}"},
      json={"subject": subject, "body": content, "status": "draft"}, timeout=30,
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
  content = body(conf, items)
  topics = " · ".join(fm["topic"] for _, fm in items)
  key = os.environ.get("BUTTONDOWN_API_KEY")
  if not key:
    print(content)
    return
  create_draft(key, f"This week's khutbah: {topics}", content)


if __name__ == "__main__":
  main()
