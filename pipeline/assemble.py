"""Turns a filled draft into the markdown files the website reads."""

from __future__ import annotations

import datetime
import json
import re
import unicodedata

from pipeline import config as cfg

HADITH_MARK = "[[hadith]]"


def slugify(text: str, max_len: int = 60) -> str:
  text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
  text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
  return text[:max_len].rstrip("-") or "khutbah"


def make_slug(date: datetime.date, topic: str) -> str:
  return f"{date.isoformat()}-{slugify(topic)}"


def title_for(draft: dict) -> str:
  return f"Khutbah: {draft['topic']} ({draft['surah_en']} {draft['ayat_label']})"


def _fixed(name: str) -> str:
  return (cfg.PROMPT_DIR / name).read_text(encoding="utf-8").strip()


def strip_hadith_marks(sections: list[dict]) -> tuple[list[dict], list[str]]:
  """Removes [[hadith]] markers. Returns (clean sections, hadith bullets)."""
  hadith, out = [], []
  for s in sections:
    bullets = []
    for b in s["bullets"]:
      if HADITH_MARK in b:
        b = b.replace(HADITH_MARK, "").strip()
        hadith.append(b)
      bullets.append(b)
    out.append({"subtitle": s["subtitle"], "bullets": bullets})
  return out, hadith


def render_body(sections: list[dict]) -> str:
  lines = ["## Opening", "", _fixed("opening.md"), "", "## First khutbah", ""]
  for s in sections:
    lines.append(f"### {s['subtitle'].strip()}")
    lines.append("")
    for b in s["bullets"]:
      b = " ".join(b.split())
      if b:
        lines.append(f"- {b}")
    lines.append("")
  lines += [_fixed("closing_first.md"), "", "## Second khutbah", "", _fixed("second_khutbah.md"), ""]
  return "\n".join(lines)


def frontmatter(fields: dict) -> str:
  # Every value is written as JSON, which is also valid YAML.
  lines = ["---"]
  for k, v in fields.items():
    lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
  lines.append("---")
  return "\n".join(lines)


def parse_frontmatter(text: str) -> tuple[dict, str]:
  if not text.startswith("---"):
    return {}, text
  _, fm, body = text.split("---", 2)
  data = {}
  for line in fm.strip().splitlines():
    if ":" not in line:
      continue
    k, v = line.split(":", 1)
    v = v.strip()
    try:
      data[k.strip()] = json.loads(v)
    except json.JSONDecodeError:
      data[k.strip()] = v.strip("'\"")
  return data, body.lstrip("\n")


def render_file(draft: dict, sections: list[dict], *, video, channel, date: datetime.date,
                version: str) -> str:
  fields = {
      "title": title_for(draft),
      "topic": draft["topic"],
      "surah": draft["surah_en"],
      "ayat": draft["ayat_label"],
      "mainAyat": draft.get("main_ayat", []),
      "summary": draft.get("summary", ""),
      "speaker": channel.speaker,
      "channel": channel.name,
      "videoId": video.video_id,
      "videoUrl": video.url,
      "videoTitle": video.title,
      "date": date.isoformat(),
      "draft": False,
      "tags": draft.get("tags", []),
      "version": version,
  }
  return frontmatter(fields) + "\n\n" + render_body(sections)
