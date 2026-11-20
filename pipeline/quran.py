"""Verified Quran text.

The model never types ayat. It writes placeholders and this module swaps them
for the exact text from the Quran.com API:

  {{quran:2:204-208}}               -> full ayat 204-208 + " – البقرة: 204-208"
  {{quran:2:255}}                   -> full ayah 255 + " – البقرة: 255"
  {{quran:2:204|وَهُوَ أَلَدُّ الْخِصَامِ}} -> that exact fragment, taken from the
                                       verified ayah text (no reference added)

If a fragment can't be found in the ayah, the model's text is kept and the run
reports a problem so you see it in the pull request.
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Protocol

# fmt: off
SURAH_NAMES_AR = [
    "الفاتحة", "البقرة", "آل عمران", "النساء", "المائدة", "الأنعام", "الأعراف", "الأنفال", "التوبة", "يونس",
    "هود", "يوسف", "الرعد", "إبراهيم", "الحجر", "النحل", "الإسراء", "الكهف", "مريم", "طه",
    "الأنبياء", "الحج", "المؤمنون", "النور", "الفرقان", "الشعراء", "النمل", "القصص", "العنكبوت", "الروم",
    "لقمان", "السجدة", "الأحزاب", "سبأ", "فاطر", "يس", "الصافات", "ص", "الزمر", "غافر",
    "فصلت", "الشورى", "الزخرف", "الدخان", "الجاثية", "الأحقاف", "محمد", "الفتح", "الحجرات", "ق",
    "الذاريات", "الطور", "النجم", "القمر", "الرحمن", "الواقعة", "الحديد", "المجادلة", "الحشر", "الممتحنة",
    "الصف", "الجمعة", "المنافقون", "التغابن", "الطلاق", "التحريم", "الملك", "القلم", "الحاقة", "المعارج",
    "نوح", "الجن", "المزمل", "المدثر", "القيامة", "الإنسان", "المرسلات", "النبأ", "النازعات", "عبس",
    "التكوير", "الانفطار", "المطففين", "الانشقاق", "البروج", "الطارق", "الأعلى", "الغاشية", "الفجر", "البلد",
    "الشمس", "الليل", "الضحى", "الشرح", "التين", "العلق", "القدر", "البينة", "الزلزلة", "العاديات",
    "القارعة", "التكاثر", "العصر", "الهمزة", "الفيل", "قريش", "الماعون", "الكوثر", "الكافرون", "النصر",
    "المسد", "الإخلاص", "الفلق", "الناس",
]

AYAH_COUNTS = [
    7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128, 111, 110, 98, 135,
    112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73, 54, 45, 83, 182, 88, 75, 85,
    54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60, 49, 62, 55, 78, 96, 29, 22, 24, 13,
    14, 11, 11, 18, 12, 12, 30, 52, 52, 44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42,
    29, 19, 36, 25, 22, 17, 19, 26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11,
    11, 8, 3, 9, 5, 4, 7, 3, 6, 3, 5, 4, 5, 6,
]
# fmt: on

PLACEHOLDER_RE = re.compile(
    r"\{\{\s*quran\s*:\s*(\d{1,3})\s*:\s*(\d{1,3})\s*(?:-\s*(\d{1,3}))?\s*(?:\|([^}]*))?\}\}"
)

# Harakat, Quranic annotation marks, superscript alef, tatweel.
_STRIP_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_CHAR_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
})
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


class AyahSource(Protocol):

  def ayah(self, surah: int, ayah: int) -> str:
    ...


def validate_ref(surah: int, start: int, end: int) -> str | None:
  """Returns an error message, or None if the reference is valid."""
  if not 1 <= surah <= 114:
    return f"surah {surah} does not exist"
  n = AYAH_COUNTS[surah - 1]
  if not 1 <= start <= n or not 1 <= end <= n:
    return f"{SURAH_NAMES_AR[surah - 1]} has {n} ayat, got {start}-{end}"
  if end < start:
    return f"bad range {start}-{end}"
  return None


def reference(surah: int, start: int, end: int) -> str:
  ayat = str(start) if start == end else f"{start}-{end}"
  return f"– {SURAH_NAMES_AR[surah - 1]}: {ayat}"


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
  """Strips diacritics and maps each kept char back to its index in text."""
  out, idx = [], []
  prev_space = False
  for i, ch in enumerate(text):
    if _STRIP_RE.match(ch):
      continue
    ch = ch.translate(_CHAR_MAP)
    if ch.isspace():
      if prev_space:
        continue
      ch, prev_space = " ", True
    else:
      prev_space = False
    out.append(ch)
    idx.append(i)
  return "".join(out), idx


def normalize(text: str) -> str:
  return _normalize_with_map(text)[0].strip()


def find_fragment(verse: str, fragment: str) -> str | None:
  """Returns the exact verified slice of verse matching fragment, or None."""
  norm_verse, idx = _normalize_with_map(verse)
  norm_frag = normalize(fragment)
  if not norm_frag:
    return None
  pos = norm_verse.find(norm_frag)
  if pos < 0:
    return None
  start = idx[pos]
  end = idx[pos + len(norm_frag) - 1] + 1
  # Keep the harakat and marks that follow the last letter.
  while end < len(verse) and _STRIP_RE.match(verse[end]):
    end += 1
  return verse[start:end].strip()


def fill(text: str, source: AyahSource) -> tuple[str, list[str]]:
  """Replaces every quran placeholder in text. Returns (text, problems)."""
  problems: list[str] = []

  def _sub(m: re.Match) -> str:
    surah, start = int(m.group(1)), int(m.group(2))
    end = int(m.group(3)) if m.group(3) else start
    frag = (m.group(4) or "").strip()
    err = validate_ref(surah, start, end)
    if err:
      problems.append(f"Invalid Quran reference {m.group(0)}: {err}")
      return frag or m.group(0)
    try:
      verses = [source.ayah(surah, a) for a in range(start, end + 1)]
    except Exception as e:  # pylint: disable=broad-except
      problems.append(f"Could not fetch {surah}:{start}-{end}: {e}")
      return frag or m.group(0)
    if frag:
      found = find_fragment(" ".join(verses), frag)
      if found is None:
        problems.append(
            f"Fragment not found in {SURAH_NAMES_AR[surah - 1]} {start}-{end}, "
            f"kept the model's Arabic, please check: {frag}"
        )
        return frag
      return found
    return " ۝ ".join(verses) + " " + reference(surah, start, end)

  return PLACEHOLDER_RE.sub(_sub, text), problems


class QuranComSource:
  """Fetches whole surahs from the Quran.com API v4 and caches them on disk."""

  API = "https://api.quran.com/api/v4/quran/verses/{script}"

  def __init__(self, script: str = "imlaei", cache_dir: pathlib.Path | None = None):
    if script not in ("imlaei", "uthmani"):
      raise ValueError("script must be 'imlaei' or 'uthmani'")
    self.script = script
    self.cache_dir = cache_dir
    self._mem: dict[int, dict[int, str]] = {}

  def _load(self, surah: int) -> dict[int, str]:
    if surah in self._mem:
      return self._mem[surah]
    cache = self.cache_dir / "quran" / self.script / f"{surah}.json" if self.cache_dir else None
    if cache and cache.exists():
      verses = {int(k): v for k, v in json.loads(cache.read_text(encoding="utf-8")).items()}
    else:
      import requests  # pylint: disable=g-import-not-at-top

      resp = requests.get(
          self.API.format(script=self.script), params={"chapter_number": surah}, timeout=30
      )
      resp.raise_for_status()
      field = f"text_{self.script}"
      verses = {}
      for v in resp.json()["verses"]:
        _, a = v["verse_key"].split(":")
        verses[int(a)] = v[field].strip()
      if len(verses) != AYAH_COUNTS[surah - 1]:
        raise RuntimeError(
            f"Quran.com returned {len(verses)} ayat for surah {surah}, "
            f"expected {AYAH_COUNTS[surah - 1]}"
        )
      if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(verses, ensure_ascii=False), encoding="utf-8")
    self._mem[surah] = verses
    return verses

  def ayah(self, surah: int, ayah: int) -> str:
    return self._load(surah)[ayah]
