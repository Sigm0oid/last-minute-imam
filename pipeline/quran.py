"""Verified Quran text.

The model never types ayat. It writes placeholders and this module swaps them
for the exact text from the Quran.com API:

  {{quran:2:204-208}}               -> full ayat 204-208 + " – البقرة: 204-208"
  {{quran:2:255}}                   -> full ayah 255 + " – البقرة: 255"
  {{quran:2:204|وَهُوَ أَلَدُّ الْخِصَامِ}} -> that exact fragment, taken from the
                                       verified ayah text (no reference added)
  {{quran:2:204-208~وَمِنَ النَّاسِ مَن}}  -> like {{quran:2:204-208}}, but first checks
                                       that ayah 204 starts with those words and
                                       shifts the range if the number was off

Cross-validation on top of that:

  - A fragment with small spelling slips (missing hamza, shadda, a letter) is
    matched word by word and replaced with the real words.
  - A fragment quoted with the wrong ayah number is searched in the nearby
    ayat, then the whole surah, then the other surahs of the talk, and the
    reference is fixed.
  - Arabic the model typed directly (outside a placeholder) is searched the
    same way and swapped for the verified text (verify_typed_arabic).

Every fix is reported so you see it in the pull request. Anything that still
can't be matched keeps the model's text and is flagged.
"""

from __future__ import annotations

import dataclasses
import difflib
import functools
import json
import pathlib
import re
from typing import Iterable, Protocol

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
    r"\{\{\s*quran\s*:\s*(\d{1,3})\s*:\s*(\d{1,3})\s*(?:-\s*(\d{1,3}))?\s*(?:\|([^}~]*))?\s*(?:~([^}]*))?\}\}"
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


def label(surah: int, start: int, end: int | None = None) -> str:
  end = start if end is None else end
  ayat = str(start) if start == end else f"{start}-{end}"
  return f"{SURAH_NAMES_AR[surah - 1]} {ayat} ({surah}:{ayat})"


# ---------------------------------------------------------------------------
# Fuzzy, word-level matching. The model often drops a hamza, a shadda or a
# letter, or quotes the right words with the wrong ayah number. These helpers
# find the closest real Quran words so we can fix the text and the reference.
# ---------------------------------------------------------------------------

# A fragment must look at least this much like the real words to be swapped.
FUZZY_MIN = 0.85


@functools.lru_cache(maxsize=20000)
def _words(text: str) -> tuple[tuple[str, str], ...]:
  """Splits text into (original word, normalized word), dropping pure marks like ۚ ۗ ۝."""
  out = []
  for w in text.split():
    n = normalize(w)
    if n:
      out.append((w, n))
  return tuple(out)


def _worth_trying(words: tuple[tuple[str, str], ...], frag_norm: list[str]) -> bool:
  """Cheap filter: at least half the fragment's words must appear exactly."""
  have = {n for _, n in words}
  hits = sum(1 for w in frag_norm if w in have)
  return hits * 2 >= len(frag_norm)


def _best_window(words, frag_norm: list[str]) -> tuple[float, int, int]:
  """Returns (score, start, end) of the window of words that best matches frag_norm."""
  if not words or not frag_norm:
    return 0.0, 0, 0
  target = " ".join(frag_norm)
  n = len(frag_norm)
  best = (0.0, 0, 0)
  sm = difflib.SequenceMatcher(autojunk=False)
  sm.set_seq2(target)
  # Only try windows lined up with a word that matches exactly (give or take
  # one word), instead of every position in the ayah.
  starts = set()
  for k, fw in enumerate(frag_norm):
    for p, (_, vw) in enumerate(words):
      if vw == fw:
        starts.update((p - k - 1, p - k, p - k + 1))
  starts = sorted(s for s in starts if 0 <= s < len(words))
  for size in {max(1, n - 1), n, n + 1}:
    for i in starts:
      cand = " ".join(w[1] for w in words[i:i + size])
      sm.set_seq1(cand)
      if sm.real_quick_ratio() <= best[0] or sm.quick_ratio() <= best[0]:
        continue
      r = sm.ratio()
      if r > best[0]:
        best = (r, i, min(i + size, len(words)))
  return best


def match_fragment(verse: str, fragment: str) -> tuple[str, float] | None:
  """Like find_fragment, but tolerates small spelling mistakes.

  Returns (verified words from the verse, similarity 0..1), or None.
  """
  exact = find_fragment(verse, fragment)
  if exact is not None:
    return exact, 1.0
  frag_norm = [n for _, n in _words(fragment)]
  if not frag_norm:
    return None
  words = _words(verse)
  if not _worth_trying(words, frag_norm):
    return None
  score, i, j = _best_window(words, frag_norm)
  # Very short fragments must be (almost) exact, or we'd match random words.
  need = FUZZY_MIN if len(frag_norm) >= 3 else 0.95
  if score < need:
    return None
  return " ".join(w[0] for w in words[i:j]), score


@dataclasses.dataclass
class Hit:
  surah: int
  ayah: int
  text: str      # verified words
  score: float   # 1.0 = exact after removing tashkeel


def _surah_verses(source: AyahSource, surah: int) -> dict[int, str]:
  verses = getattr(source, "verses", None)
  if verses:
    return verses(surah)
  out = {}
  for a in range(1, AYAH_COUNTS[surah - 1] + 1):
    try:
      out[a] = source.ayah(surah, a)
    except Exception:  # pylint: disable=broad-except
      continue
  return out


def locate(fragment: str, source: AyahSource, surahs: Iterable[int],
           near: tuple[int, int] | None = None) -> Hit | None:
  """Finds where fragment really is.

  Looks first at the ayat around `near` (surah, ayah), then in every ayah of
  `surahs`. Ayat are searched one by one and in pairs, so a phrase that runs
  over an ayah break is found too.
  """
  best: Hit | None = None
  order: list[tuple[int, list[int]]] = []
  if near:
    s, a = near
    order.append((s, [x for x in range(a - 3, a + 4) if 1 <= x <= AYAH_COUNTS[s - 1]]))
  for s in dict.fromkeys(surahs):
    if 1 <= s <= 114:
      order.append((s, list(range(1, AYAH_COUNTS[s - 1] + 1))))
  seen = set()
  for s, ayat in order:
    try:
      verses = _surah_verses(source, s)
    except Exception:  # pylint: disable=broad-except
      continue
    ayat = [a for a in ayat if (s, a) not in seen and a in verses]
    seen.update((s, a) for a in ayat)
    # Single ayat first. Pairs only for phrases that run over an ayah break;
    # a pair hit is credited to the ayah where the phrase starts.
    for pairs in (False, True):
      for a in ayat:
        if pairs and a + 1 not in verses:
          continue
        text = verses[a] + " " + verses[a + 1] if pairs else verses[a]
        m = match_fragment(text, fragment)
        if m and (best is None or m[1] > best.score):
          best = Hit(s, a, m[0], m[1])
          if best.score == 1.0:
            return best
      if best and best.score >= 0.95:
        return best
  return best


def fill(text: str, source: AyahSource, search_surahs: Iterable[int] = ()) -> tuple[str, list[str]]:
  """Replaces every quran placeholder in text. Returns (text, notes).

  Notes are things a human should look at: fixed references, fixed spelling,
  and Arabic we could not verify.
  """
  problems: list[str] = []
  search_surahs = list(search_surahs)

  def _sub(m: re.Match) -> str:
    surah, start = int(m.group(1)), int(m.group(2))
    end = int(m.group(3)) if m.group(3) else start
    frag = (m.group(4) or "").strip()
    check = (m.group(5) or "").strip()
    if not 1 <= surah <= 114:
      problems.append(f"Invalid Quran reference {m.group(0)}: surah {surah} does not exist")
      return frag or check or m.group(0)
    err = validate_ref(surah, start, end)
    if err and not frag:
      problems.append(f"Invalid Quran reference {m.group(0)}: {err}")
      return check or m.group(0)
    asked = label(surah, start, end)
    if frag:
      try:
        verses = [source.ayah(surah, a) for a in range(start, end + 1)] if not err else []
      except Exception as e:  # pylint: disable=broad-except
        problems.append(f"Could not fetch {surah}:{start}-{end}: {e}")
        return frag
      found = match_fragment(" ".join(verses), frag) if verses else None
      if found and found[1] == 1.0:
        return found[0]
      hit = locate(frag, source, [surah] + search_surahs, near=None if err else (surah, start))
      if hit and (found is None or hit.score > found[1]):
        inside = hit.surah == surah and start <= hit.ayah <= end and not err
        if not inside:
          problems.append(f"Fixed reference: the words are in {label(hit.surah, hit.ayah)}, "
                          f"not {asked}: {hit.text}")
        else:
          problems.append(f"Fixed spelling in {label(hit.surah, hit.ayah)}: model wrote {frag!r}")
        return hit.text
      if found:
        problems.append(f"Fixed spelling in {asked}: model wrote {frag!r}")
        return found[0]
      problems.append(f"Fragment not found in the Quran near {asked}, "
                      f"kept the model's Arabic, please check: {frag}")
      return frag
    if check:
      # The model gave the first words of the first ayah. Make sure the numbers
      # point at those words; if not, shift the range to where they really are.
      first = source.ayah(surah, start)
      got = match_fragment(first, check)
      if not got or got[1] < 0.95:
        hit = locate(check, source, [surah] + search_surahs, near=(surah, start))
        if hit and hit.score >= FUZZY_MIN:
          old = label(surah, start, end)
          surah, start, end = hit.surah, hit.ayah, hit.ayah + (end - start)
          end = min(end, AYAH_COUNTS[surah - 1])
          problems.append(f"Fixed reference: {old} -> {label(surah, start, end)} "
                          f"(the ayah that starts with {check!r})")
        else:
          problems.append(f"Could not confirm {label(surah, start, end)} starts with {check!r}, "
                          f"please check the reference")
    try:
      verses = [source.ayah(surah, a) for a in range(start, end + 1)]
    except Exception as e:  # pylint: disable=broad-except
      problems.append(f"Could not fetch {surah}:{start}-{end}: {e}")
      return m.group(0)
    return " ۝ ".join(verses) + " " + reference(surah, start, end)

  return PLACEHOLDER_RE.sub(_sub, text), problems


# Common Arabic phrases that are fine to type and are not Quran quotes.
_ALLOWED_PHRASES = {
    normalize(p) for p in (
        "صلى الله عليه وسلم", "عليه السلام", "عليهم السلام", "رضي الله عنه", "رضي الله عنها",
        "رضي الله عنهم", "سبحانه وتعالى", "عز وجل", "جل جلاله", "تبارك وتعالى",
        "الحمد لله", "إن شاء الله", "ما شاء الله", "سبحان الله", "الله أكبر", "جزاكم الله خيرا",
        "بسم الله الرحمن الرحيم", "أعوذ بالله من الشيطان الرجيم", "لا إله إلا الله",
    )
}
_ARABIC_RUN_RE = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+"
    r"(?:[\s\u060C\u061B:.,()«»\"']+[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+)*"
)
# Arabic runs shorter than this are not checked (names, single words, honorifics).
MIN_CHECK_WORDS = 3


def verify_typed_arabic(text: str, source: AyahSource, surahs: Iterable[int]) -> tuple[str, list[str]]:
  """Cross-checks Arabic the model typed directly (outside placeholders).

  If a run of Arabic words is found in the Quran (in `surahs`), it is swapped
  for the verified words and noted. If it can't be found, it is left alone and
  flagged so a human checks it. Call this before fill().
  """
  notes: list[str] = []
  surahs = list(surahs)
  pieces = []
  last = 0
  for m in PLACEHOLDER_RE.finditer(text):
    pieces.append((text[last:m.start()], True))
    pieces.append((m.group(0), False))
    last = m.end()
  pieces.append((text[last:], True))

  def _check(m: re.Match) -> str:
    run = m.group(0)
    norm = normalize(run)
    if len(norm.split()) < MIN_CHECK_WORDS or norm in _ALLOWED_PHRASES:
      return run
    hit = locate(run, source, surahs)
    if hit and hit.score >= FUZZY_MIN:
      tag = "" if hit.score == 1.0 else " (spelling fixed)"
      notes.append(f"Typed Arabic matched {label(hit.surah, hit.ayah)}{tag}, "
                   f"swapped for the verified text: {hit.text}")
      return hit.text
    notes.append(f"Typed Arabic not found in the Quran (searched {len(surahs)} surahs). "
                 f"If it's an ayah, fix it; if it's a hadith or dua, verify it: {run}")
    return run

  out = "".join(_ARABIC_RUN_RE.sub(_check, p) if plain else p for p, plain in pieces)
  return out, notes


def surahs_in(draft: dict) -> list[int]:
  """Every surah the draft mentions in main_ayat, hinted_arabic or placeholders."""
  found: list[int] = []
  for ref in draft.get("main_ayat", []):
    m = re.match(r"\s*(\d{1,3})\s*:", ref)
    if m:
      found.append(int(m.group(1)))
  blob = json.dumps(draft, ensure_ascii=False)
  found += [int(m.group(1)) for m in PLACEHOLDER_RE.finditer(blob)]
  found += [int(m.group(1)) for m in re.finditer(r"\b(\d{1,3}):\d{1,3}\b", " ".join(draft.get("hinted_arabic", [])))]
  return [s for s in dict.fromkeys(found) if 1 <= s <= 114]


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

  def verses(self, surah: int) -> dict[int, str]:
    return self._load(surah)
