"""Cheap, deterministic checks on a raw draft (before Quran placeholders are filled)."""

from __future__ import annotations

import re

from pipeline import quran

MAX_WORDS = 40
BANNED = re.compile(
    r"(?i)\b(subscribe|patreon|sponsor(ed|ship)?|bayyinah\s*tv|bayyinah\.com|"
    r"link in the description|gift of the quran|donate now)\b"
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
  for key in ("sections", "short_sections"):
    sections = draft.get(key) or []
    label = "full" if key == "sections" else "short"
    if not sections:
      msgs.append(f"[{label}] no sections")
      continue
    first = sections[0]["subtitle"].strip().lower()
    # A khutbah with no main surah is fine and has no "The ayah" section.
    if not no_surah and not first.startswith(("the ayah", "the ayat")):
      msgs.append(f"[{label}] first section should be 'The ayah' / 'The ayat', got {sections[0]['subtitle']!r}")
    for s in sections:
      n = len(s["bullets"])
      if n < 2 or n > 8:
        msgs.append(f"[{label}] section {s['subtitle']!r} has {n} bullets (aim for 4-6)")
      for b in s["bullets"]:
        plain = quran.PLACEHOLDER_RE.sub("", b)
        words = len(re.findall(r"[A-Za-z']+", plain))
        if words > MAX_WORDS:
          msgs.append(f"[{label}] long bullet ({words} words): {b[:80]}...")
        if BANNED.search(b):
          msgs.append(f"[{label}] ERROR promo text: {b[:80]}")
        for w in set(m.group(0) for m in HARD_WORDS.finditer(plain)):
          msgs.append(f"[{label}] hard word {w!r}: {b[:60]}...")
        # Arabic typed outside a placeholder is cross-checked against the Quran
        # later (quran.verify_typed_arabic), which reports what it fixed or
        # couldn't find, so lint doesn't flag it here.
  total = sum(len(s["bullets"]) for s in draft.get("short_sections") or [])
  if total and not 25 <= total <= 60:
    msgs.append(f"[short] {total} bullets, aim for 40-50")
  return msgs
