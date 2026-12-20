"""Cheap, deterministic checks on a raw draft (before Quran placeholders are filled)."""

from __future__ import annotations

import re

from pipeline import assemble
from pipeline import quran

MAX_WORDS = 40
BANNED = re.compile(
    r"(?i)\b(subscribe|patreon|sponsor(ed|ship)?|bayyinah\s*tv|bayyinah\.com|"
    r"yaqeen\s+(membership|app)|link in the description|gift of the quran|donate now)\b"
)
HARD_WORDS = re.compile(
    r"(?i)\b(nevertheless|consequently|furthermore|moreover|utili[sz]e|notwithstanding|"
    r"paradigm|juxtapos\w*|ramification\w*|quintessential|multifaceted|whereby|henceforth)\b"
)


def has_no_surah(draft: dict) -> bool:
  """True when the draft says the talk has no main surah (surah_en is "")."""
  return "surah_en" in draft and not (draft.get("surah_en") or "").strip() \
      and not draft.get("main_ayat")


def lint(draft: dict) -> list[str]:
  msgs: list[str] = []
  no_surah = has_no_surah(draft)

  # Full version: clean prose paragraphs keeping the speaker's own words.
  full_sections = draft.get("sections") or []
  if not full_sections:
    msgs.append("[full] no sections")
  else:
    for s in full_sections:
      _, items = assemble.section_items(s)
      if not items:
        msgs.append(f"[full] section {s['subtitle']!r} has no paragraphs")
      for p in items:
        if BANNED.search(p):
          msgs.append(f"[full] ERROR promo text: {p[:80]}")

  # Short version: simple read-aloud bullets following the short-version style rules.
  short_sections = draft.get("short_sections") or []
  if not short_sections:
    msgs.append("[short] no sections")
  else:
    first = short_sections[0]["subtitle"].strip().lower()
    # A khutbah with no main surah is fine and has no "The ayah" section.
    if not no_surah and not first.startswith(("the ayah", "the ayat")):
      msgs.append(
          f"[short] first section should be 'The ayah' / 'The ayat', got {short_sections[0]['subtitle']!r}"
      )
    total = 0
    for s in short_sections:
      _, bullets = assemble.section_items(s)
      n = len(bullets)
      total += n
      if n < 2 or n > 8:
        msgs.append(f"[short] section {s['subtitle']!r} has {n} bullets (aim for 4-6)")
      for b in bullets:
        plain = quran.PLACEHOLDER_RE.sub("", b)
        words = len(re.findall(r"[A-Za-z']+", plain))
        if words > MAX_WORDS:
          msgs.append(f"[short] long bullet ({words} words): {b[:80]}...")
        if BANNED.search(b):
          msgs.append(f"[short] ERROR promo text: {b[:80]}")
        for w in set(m.group(0) for m in HARD_WORDS.finditer(plain)):
          msgs.append(f"[short] hard word {w!r}: {b[:60]}...")
        # Arabic typed outside a placeholder is cross-checked against the Quran
        # later (quran.verify_typed_arabic), which reports what it fixed or
        # couldn't find, so lint doesn't flag it here.
    if total and not 25 <= total <= 60:
      msgs.append(f"[short] {total} bullets, aim for 40-50")

  return msgs
