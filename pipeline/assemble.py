"""Turns a filled draft into the markdown files the website reads."""

from __future__ import annotations

import datetime
import json
import re
import unicodedata

HADITH_MARK = "[[hadith]]"


def slugify(text: str, max_len: int = 60) -> str:
  text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
  text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
  return text[:max_len].rstrip("-") or "khutbah"


def make_slug(date: datetime.date, topic: str) -> str:
  return f"{date.isoformat()}-{slugify(topic)}"


def upload_date(published_at: str, fallback: datetime.date) -> datetime.date:
  """Date part of the video's upload time (ISO 8601 or yt-dlp YYYYMMDD)."""
  s = (published_at or "").strip()
  for text, fmt in ((s[:10], "%Y-%m-%d"), (s[:8], "%Y%m%d")):
    try:
      return datetime.datetime.strptime(text, fmt).date()
    except ValueError:
      pass
  return fallback


# Placeholder speakers that must never reach the site.
PLACEHOLDER_SPEAKERS = {"", "various", "unknown"}
# Honorifics are dropped because the site lists plain names ("Nouman Ali Khan").
_HONORIFIC = (
    r"(?:sh|shk|shaykh|shaikh|sheikh|sheikha|shaykha|ustadh|ustadha|ustadhah|ustaz|"
    r"imam|dr|mufti|br|sr|brother|sister|prof|professor|hafiz|qari|maulana|mawlana|moulana)\.?"
)
_HONORIFIC_RE = re.compile(rf"(?i)^(?:{_HONORIFIC}\s+)+")
_BY_RE = re.compile(r"(?i)\bby\s+([^|()\[\]\-–—,:#]+)")


def speaker_from_title(title: str) -> str:
  """Finds the speaker in titles like '... | Khutbah by Sh. Mohammad Elshinawy'."""
  for m in reversed(list(_BY_RE.finditer(title or ""))):
    name = _HONORIFIC_RE.sub("", m.group(1).strip()).strip(" .")
    words = name.split()
    if 1 <= len(words) <= 5 and words[0][:1].isupper():
      return " ".join(words)
  return ""


def resolve_speaker(channel, video_title: str) -> str:
  """The channel's speaker, or (for "Various") the one named in the title, else the channel."""
  speaker = (channel.speaker or "").strip()
  if speaker.lower() not in PLACEHOLDER_SPEAKERS:
    return speaker
  return speaker_from_title(video_title) or channel.name


def title_for(draft: dict) -> str:
  surah = " ".join(x for x in (draft.get("surah_en", ""), draft.get("ayat_label", "")) if x.strip())
  return f"Khutbah: {draft['topic']} ({surah})" if surah else f"Khutbah: {draft['topic']}"


def section_items(section: dict) -> tuple[str, list[str]]:
  """Returns (key, items) for a section using either 'paragraphs' (full) or 'bullets' (short)."""
  if "paragraphs" in section:
    return "paragraphs", list(section.get("paragraphs") or [])
  return "bullets", list(section.get("bullets") or [])


def strip_hadith_marks(sections: list[dict]) -> tuple[list[dict], list[str]]:
  """Removes [[hadith]] markers. Returns (clean sections, hadith items)."""
  hadith, out = [], []
  for s in sections:
    key, items = section_items(s)
    cleaned = []
    for item in items:
      if HADITH_MARK in item:
        item = item.replace(HADITH_MARK, "").strip()
        hadith.append(item)
      cleaned.append(item)
    out.append({"subtitle": s["subtitle"], key: cleaned})
  return out, hadith


def render_body(sections: list[dict], *, topic: str = "", version: str = "full") -> str:
  lines: list[str] = []
  if topic.strip():
    lines += [f"# Khutbah: {topic.strip()}", ""]
  as_bullets = version == "short"
  for s in sections:
    key, items = section_items(s)
    use_bullets = as_bullets and key != "paragraphs"
    lines.append(f"### {s['subtitle'].strip()}")
    lines.append("")
    if use_bullets:
      for b in items:
        b = " ".join(b.split())
        if b:
          lines.append(f"- {b}")
      lines.append("")
    else:
      for p in items:
        p = " ".join(p.split())
        if p:
          lines.append(p)
          lines.append("")
  return "\n".join(lines).rstrip() + "\n"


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
      # No main surah is allowed: empty strings, the site shows "No surah".
      "surah": (draft.get("surah_en") or "").strip(),
      "ayat": (draft.get("ayat_label") or "").strip(),
      "mainAyat": draft.get("main_ayat", []),
      "summary": draft.get("summary", ""),
      "speaker": resolve_speaker(channel, video.title),
      "channel": channel.name,
      "videoId": video.video_id,
      "videoUrl": video.url,
      "videoTitle": video.title,
      "date": date.isoformat(),
      "draft": False,
      "tags": draft.get("tags", []),
      "version": version,
  }
  return frontmatter(fields) + "\n\n" + render_body(sections, topic=draft["topic"], version=version)
