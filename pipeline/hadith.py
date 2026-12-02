"""Cross-checks hadith quotes against major collections from fawazahmed0/hadith-api.

Downloads Arabic editions from jsDelivr once and caches them under `.cache/hadith/`.
Matching is purely advisory for human review in PR checklists: it never modifies
khutbah text automatically and never crashes a run on network errors.
"""

from __future__ import annotations

import dataclasses
import difflib
import json
import math
import pathlib
import re
import urllib.request
from typing import Iterable

from pipeline import config as cfg

CDN_BASE = "https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions"
DEFAULT_CACHE_DIR = cfg.CACHE_DIR / "hadith"

# Canonical collection key -> (human display name, sunnah.com slug).
COLLECTIONS: dict[str, tuple[str, str]] = {
    "bukhari": ("Sahih al-Bukhari", "bukhari"),
    "muslim": ("Sahih Muslim", "muslim"),
    "abudawud": ("Sunan Abi Dawud", "abudawud"),
    "tirmidhi": ("Jami' at-Tirmidhi", "tirmidhi"),
    "nasai": ("Sunan an-Nasa'i", "nasai"),
    "ibnmajah": ("Sunan Ibn Majah", "ibnmajah"),
    "malik": ("Muwatta Malik", "malik"),
}

# Editions where the dataset leaves grades=[] because the whole book is Sahih.
_SAHIH_COLLECTIONS = {"bukhari", "muslim"}

# Preferred scholar order when summarizing multiple grade entries.
_PREFERRED_GRADERS = ("Al-Albani", "Shuaib Al Arnaut", "Zubair Ali Zai")

# Tashkeel (U+064B-U+065F, U+0670, U+06D6-U+06ED), honorific marks (U+0610-U+061A),
# tatweel (U+0640), and zero-width / directional formatting chars.
_STRIP_MARKS_RE = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\u200B-\u200F\u202A-\u202E\uFEFF]"
)
_CHAR_MAP = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ى": "ي",
    "ة": "ه",
    "ؤ": "و",
    "ئ": "ي",
})
# Punctuation, quote marks, brackets, dashes, and Arabic decorative marks.
_PUNCT_RE = re.compile(
    r"[\"'`«»“”‘’„‚‹›()\[\]{}<>.,;:!?؟،؛؞٪٫٬٭۝۞…—–\-_/\\|~^*+=@#&]"
)

# Arabic script runs (excluding ligature honorifics ﷺ U+FDFA / ﷻ U+FDFB).
_ARABIC_CHAR = r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDF9\uFE70-\uFEFF]"
_ARABIC_RUN_RE = re.compile(
    rf"{_ARABIC_CHAR}+(?:[\s\u060C\u061B\u061F:.,()«»\"'—–\-]+{_ARABIC_CHAR}+)*"
)

_WEAK_GRADE_RE = re.compile(
    r"(?:da['’`]?if|dha['’`]?if|weak|mawdu['’`]?|maudu['’`]?|"
    r"fabricated|munkar|batil|sha+dh|matru[uk]|kadhib|fake)",
    re.IGNORECASE,
)

POSSIBLE_MIN_SCORE = 0.5


def normalize(text: str) -> str:
  """Normalizes Arabic text for comparison.

  Strips tashkeel (U+064B-U+065F, U+0670, U+06D6-U+06ED), tatweel (U+0640),
  punctuation and quote marks; unifies alef/yaa/taa marbuta/hamza variants;
  and collapses whitespace.
  """
  if not text:
    return ""
  s = _STRIP_MARKS_RE.sub("", text)
  s = s.translate(_CHAR_MAP)
  s = _PUNCT_RE.sub(" ", s)
  return " ".join(s.split())


_HONORIFIC_RUNS = {
    normalize(p) for p in (
        "صلى الله عليه وسلم",
        "عليه الصلاة والسلام",
        "عليه السلام",
        "عليهم السلام",
        "رضي الله عنه",
        "رضي الله عنها",
        "رضي الله عنهما",
        "رضي الله عنهم",
        "رضي الله عنهن",
        "رحمه الله",
        "رحمها الله",
        "رحمهم الله",
        "سبحانه وتعالى",
        "عز وجل",
        "جل جلاله",
        "تبارك وتعالى",
    )
}


def extract_arabic(text: str) -> str:
  """Extracts the main Arabic hadith quote from a mixed-language bullet."""
  if not text:
    return ""
  cleaned = text.replace("\ufdfa", " ").replace("\ufdfb", " ")
  runs = []
  for m in _ARABIC_RUN_RE.finditer(cleaned):
    raw = m.group(0).strip()
    norm = normalize(raw)
    if not norm or norm in _HONORIFIC_RUNS:
      continue
    runs.append((len(norm.split()), len(norm), raw))
  if not runs:
    return ""
  runs.sort(key=lambda item: (item[0], item[1]), reverse=True)
  return runs[0][2]


def is_weak_grade(grade: str) -> bool:
  """True when the hadith grade indicates a weak or fabricated narration."""
  if not grade:
    return False
  return bool(_WEAK_GRADE_RE.search(grade))


def canonical_name(name: str) -> str:
  """Maps an edition or collection name (e.g. 'ara-bukhari' or 'bukhari') to its key."""
  key = name.strip().lower()
  if key.startswith("ara-"):
    key = key[4:]
  if key.endswith("1") and key[:-1] in COLLECTIONS:
    key = key[:-1]
  return key


def edition_name(name: str) -> str:
  """Returns the fawazahmed0/hadith-api Arabic edition name (e.g. 'ara-bukhari')."""
  raw = name.strip().lower()
  if raw.startswith("ara-"):
    return raw
  return f"ara-{canonical_name(raw)}"


def _format_number(collection: str, item: dict) -> tuple[str, str]:
  """Returns (display_number, sunnah_url_number) for a raw hadith record."""
  if collection == "muslim":
    arabic = item.get("arabicnumber")
    if arabic is not None and str(arabic).strip():
      s = str(arabic).strip()
      if "." in s:
        base, sub = s.split(".", 1)
        if sub.isdigit() and 1 <= int(sub) <= 26:
          num = f"{base}{chr(ord('a') + int(sub) - 1)}"
          return num, num
      return s, s

  raw_num = item.get("hadithnumber")
  if raw_num is None:
    raw_num = item.get("arabicnumber", "")
  if isinstance(raw_num, float) and raw_num.is_integer():
    s = str(int(raw_num))
    return s, s
  s = str(raw_num).strip()
  url_num = s.split(".", 1)[0] if "." in s else s
  return s, url_num


def _extract_grade(collection: str, item: dict) -> str:
  """Summarizes the grades list of a hadith record into a single grade string."""
  raw_grades = item.get("grades") or []
  cleaned: list[tuple[str, str]] = []
  for entry in raw_grades:
    if not isinstance(entry, dict):
      continue
    g = str(entry.get("grade") or "").strip()
    if not g or g == "-":
      continue
    scholar = str(entry.get("name") or "").strip()
    cleaned.append((scholar, g))

  if cleaned:
    for preferred in _PREFERRED_GRADERS:
      for scholar, g in cleaned:
        if scholar.lower() == preferred.lower():
          return g
    return cleaned[0][1]

  if collection in _SAHIH_COLLECTIONS:
    ref = item.get("reference") or {}
    # Sahih Muslim's Muqaddimah (book 0, no arabicnumber) is not graded Sahih as a whole.
    if collection == "muslim" and ref.get("book") == 0 and item.get("arabicnumber") is None:
      return "unknown"
    return "Sahih"

  return "unknown"


@dataclasses.dataclass(frozen=True)
class HadithEntry:
  number: str
  url_number: str
  text: str
  norm: str
  words: tuple[str, ...]
  grade: str
  is_weak: bool


class Collection:
  """Indexed hadith collection ready for fast word-level search."""

  def __init__(self, key: str, display_name: str, slug: str, entries: list[HadithEntry]):
    self.key = key
    self.display_name = display_name
    self.slug = slug
    self.entries = entries
    self.word_index: dict[str, list[int]] = {}
    for idx, entry in enumerate(entries):
      for w in set(entry.words):
        self.word_index.setdefault(w, []).append(idx)


class CollectionSet(list):
  """List of loaded collections plus failure metadata for graceful degradation."""

  def __init__(self, collections: Iterable[Collection] = (), failed: Iterable[str] = ()):
    super().__init__(collections)
    self.failed: list[str] = list(failed)

  @property
  def unavailable(self) -> bool:
    return not self and bool(self.failed)


@dataclasses.dataclass(frozen=True)
class Match:
  collection: str        # sunnah.com slug / collection key, e.g. "bukhari"
  collection_name: str   # human display name, e.g. "Sahih al-Bukhari"
  number: str            # e.g. "1", "55a", "6018"
  score: float           # similarity 0.0..1.0
  grade: str             # e.g. "Sahih", "Hasan", "Daif", "unknown"
  text: str              # matched Arabic text from the collection
  link: str              # https://sunnah.com/<collection>:<number>
  status: str            # "found" or "possible"
  is_weak: bool


@dataclasses.dataclass(frozen=True)
class CheckResult:
  status: str            # "found", "possible", "not_found", or "unavailable"
  match: Match | None = None


_INLINE_HONORIFICS_RE = re.compile(
    r"\b(?:صلي الله عليه وسلم|عليه الصلاه والسلام|رضي الله عنه(?:م|ما|ن|ا)?)\b"
)


def _search_norm(norm: str) -> str:
  """Removes inline salawat/honorifics so 'قال رسول الله ﷺ ...' matches 'قال رسول الله صلى الله عليه وسلم ...'."""
  stripped = " ".join(_INLINE_HONORIFICS_RE.sub(" ", norm).split())
  return stripped or norm


def collection_from_data(name: str, data: dict) -> Collection:
  """Builds an indexed Collection from a parsed fawazahmed0/hadith-api JSON dict."""
  key = canonical_name(name)
  meta_name = (data.get("metadata") or {}).get("name")
  default_display, slug = COLLECTIONS.get(key, (meta_name or key.title(), key))
  entries: list[HadithEntry] = []
  for item in data.get("hadiths", []):
    text = str(item.get("text") or "").strip()
    if not text:
      continue
    norm = _search_norm(normalize(text))
    words = tuple(norm.split())
    if not words:
      continue
    number, url_number = _format_number(key, item)
    grade = _extract_grade(key, item)
    entries.append(HadithEntry(
        number=number,
        url_number=url_number,
        text=text,
        norm=norm,
        words=words,
        grade=grade,
        is_weak=is_weak_grade(grade),
    ))
  return Collection(key=key, display_name=default_display, slug=slug, entries=entries)


def _http_get_json(url: str, timeout: int = 30) -> object:
  """Fetches JSON from url, using requests when installed and urllib otherwise."""
  try:
    import requests  # pylint: disable=g-import-not-at-top
  except ImportError:
    requests = None

  if requests is not None:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()

  with urllib.request.urlopen(url, timeout=timeout) as resp:
    return json.loads(resp.read().decode("utf-8"))


def _fetch_edition(edition: str, timeout: int = 30) -> dict:
  """Downloads an edition from jsDelivr, trying .min.json first with .json fallback."""
  last_err: Exception | None = None
  for suffix in (".min.json", ".json"):
    url = f"{CDN_BASE}/{edition}{suffix}"
    try:
      data = _http_get_json(url, timeout=timeout)
      if isinstance(data, dict) and "hadiths" in data:
        return data
      raise ValueError(f"Unexpected JSON shape from {url}")
    except Exception as exc:  # pylint: disable=broad-except
      last_err = exc
  assert last_err is not None
  raise last_err


def load_collections(
    names: Iterable[str],
    cache_dir: pathlib.Path | None = DEFAULT_CACHE_DIR,
    timeout: int = 30,
) -> CollectionSet:
  """Loads and caches Arabic hadith editions. Never raises on network errors."""
  loaded: list[Collection] = []
  failed: list[str] = []
  for name in names:
    ed = edition_name(name)
    cache_path = cache_dir / f"{ed}.json" if cache_dir is not None else None
    data = None
    if cache_path and cache_path.exists():
      try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
      except (OSError, ValueError):
        data = None
    if data is None:
      try:
        data = _fetch_edition(ed, timeout=timeout)
      except Exception:  # pylint: disable=broad-except
        failed.append(name)
        continue
      if cache_path is not None:
        try:
          cache_path.parent.mkdir(parents=True, exist_ok=True)
          cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
          pass
    loaded.append(collection_from_data(name, data))
  return CollectionSet(loaded, failed=failed)


def _best_window_score(entry_words: tuple[str, ...], q_words: tuple[str, ...]) -> float:
  """Best word-level similarity (0..1) of any window in entry_words against q_words.

  Uses difflib.SequenceMatcher on normalized word tuples so unrelated Arabic
  sentences do not score high from shared common letters, while giving soft
  credit for aligned words with minor spelling slips (char similarity >= 0.75).
  """
  n = len(q_words)
  m = len(entry_words)
  if not n or not m:
    return 0.0

  q_pos: dict[str, list[int]] = {}
  for k, qw in enumerate(q_words):
    q_pos.setdefault(qw, []).append(k)

  starts: set[int] = set()
  margin = 1 if n <= 5 else 0
  for p, ew in enumerate(entry_words):
    positions = q_pos.get(ew)
    if not positions:
      continue
    for k in positions:
      for delta in range(-margin, margin + 1):
        s = p - k + delta
        if 0 <= s < m:
          starts.add(s)
  if not starts:
    return 0.0

  if n <= 3:
    sizes = (n,)
  elif n <= 5:
    sizes = (n - 1, n, n + 1)
  elif n < 10:
    sizes = (n - 2, n, n + 2)
  else:
    sizes = (max(1, n - 4), max(1, n - 2), n, n + 2, n + 4)

  best = 0.0
  sm = difflib.SequenceMatcher(autojunk=False)
  sm.set_seq2(q_words)
  ordered_starts = sorted(starts)
  for size in sizes:
    for i in ordered_starts:
      win = entry_words[i : i + size]
      denom = max(len(win), n)
      if len(win) < n and (len(win) / n) <= best:
        continue
      sm.set_seq1(win)
      # Fast exact-word ratio check before checking fuzzy word replacements.
      matched_weight = 0.0
      for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
          matched_weight += i2 - i1
        elif tag == "replace":
          for a, b in zip(win[i1:i2], q_words[j1:j2]):
            if abs(len(a) - len(b)) <= 2:
              cs = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
              if cs >= 0.75:
                matched_weight += cs
      score = matched_weight / denom
      if score > best:
        best = score
        if best >= 1.0:
          return 1.0
  return best


def _find_in_collection(
    col: Collection, norm_query: str, q_words: tuple[str, ...]
) -> tuple[float, HadithEntry] | None:
  """Finds the best-matching hadith in a single Collection."""
  unique_words = list(dict.fromkeys(q_words))
  posting_lists = [col.word_index.get(w) for w in unique_words]

  # Fast path: exact whole-word phrase match via posting list intersection.
  if all(posting_lists):
    ordered_lists = sorted(posting_lists, key=len)
    common = set(ordered_lists[0])
    for pl in ordered_lists[1:]:
      common.intersection_update(pl)
      if not common:
        break
    if common:
      needle = f" {norm_query} "
      weak_exact: HadithEntry | None = None
      for idx in sorted(common):
        entry = col.entries[idx]
        if needle in f" {entry.norm} ":
          if not entry.is_weak:
            return 1.0, entry
          if weak_exact is None:
            weak_exact = entry
      if weak_exact is not None:
        return 1.0, weak_exact

  # Candidate retrieval by IDF-weighted word overlap.
  weighted: dict[int, float] = {}
  hits: dict[int, int] = {}
  for pl in posting_lists:
    if not pl:
      continue
    w_idf = 1.0 / math.log2(2.0 + len(pl))
    for idx in pl:
      weighted[idx] = weighted.get(idx, 0.0) + w_idf
      hits[idx] = hits.get(idx, 0) + 1

  if not weighted:
    return None

  min_hits = 2 if len(unique_words) >= 3 else 1
  candidates = [idx for idx, h in hits.items() if h >= min_hits]
  if not candidates:
    candidates = list(weighted)
  candidates.sort(key=lambda idx: (weighted[idx], hits[idx], -idx), reverse=True)

  best_score = 0.0
  best_entry: HadithEntry | None = None
  for idx in candidates[:25]:
    entry = col.entries[idx]
    score = _best_window_score(entry.words, q_words)
    if score > best_score or (
        score == best_score and best_entry is not None and best_entry.is_weak and not entry.is_weak
    ):
      best_score = score
      best_entry = entry
      if best_score == 1.0 and not best_entry.is_weak:
        break

  if best_entry is None:
    return None
  return best_score, best_entry


def find(
    text: str,
    collections: Iterable[Collection] | dict[str, Collection],
    min_score: float = 0.8,
) -> Match | None:
  """Finds the best match for the Arabic hadith inside `text`.

  Thresholds:
    - score >= min_score        -> Match with status="found"
    - 0.5 <= score < min_score  -> Match with status="possible"
    - score < 0.5               -> None (not found)
  """
  arabic = extract_arabic(text)
  norm_query = _search_norm(normalize(arabic))
  q_words = tuple(norm_query.split())
  if len(q_words) < 2:
    return None

  cols = list(collections.values()) if isinstance(collections, dict) else list(collections)
  best: tuple[float, Collection, HadithEntry] | None = None

  for col in cols:
    hit = _find_in_collection(col, norm_query, q_words)
    if hit is None:
      continue
    score, entry = hit
    if best is None or score > best[0] or (
        score == best[0] and best[2].is_weak and not entry.is_weak
    ):
      best = (score, col, entry)
      if score == 1.0 and not entry.is_weak:
        break

  if best is None or best[0] < POSSIBLE_MIN_SCORE:
    return None

  score, col, entry = best
  status = "found" if score >= min_score else "possible"
  return Match(
      collection=col.slug,
      collection_name=col.display_name,
      number=entry.number,
      score=round(score, 4),
      grade=entry.grade,
      text=entry.text,
      link=f"https://sunnah.com/{col.slug}:{entry.url_number}",
      status=status,
      is_weak=entry.is_weak,
  )


def check(
    text: str,
    collections: CollectionSet | Iterable[Collection] | None,
    min_score: float = 0.8,
) -> CheckResult:
  """Cross-checks a hadith bullet and returns a structured CheckResult."""
  if collections is None:
    return CheckResult(status="unavailable")
  if isinstance(collections, CollectionSet) and collections.unavailable:
    return CheckResult(status="unavailable")
  match = find(text, collections, min_score=min_score)
  if match is None:
    return CheckResult(status="not_found")
  return CheckResult(status=match.status, match=match)


def format_check(bullet: str, result: CheckResult) -> str:
  """Formats a CheckResult as a PR checklist item."""
  if result.status == "unavailable":
    return f"- [ ] Hadith check unavailable (verify on sunnah.com): {bullet}"
  m = result.match
  if result.status == "found" and m is not None:
    if m.is_weak:
      return (
          f"- [ ] ⚠️ Hadith NOT found in the collections (or graded weak): "
          f"{m.collection_name} {m.number} (grade: {m.grade}, score {m.score:.2f}) "
          f"{m.link} — {bullet}"
      )
    return (
        f"- [ ] Hadith found: {m.collection_name} {m.number} "
        f"(grade: {m.grade}, score {m.score:.2f}) {m.link} — {bullet}"
    )
  if result.status == "possible" and m is not None:
    if m.is_weak:
      return (
          f"- [ ] ⚠️ Hadith NOT found in the collections (or graded weak): "
          f"possible match {m.collection_name} {m.number} (grade: {m.grade}, "
          f"score {m.score:.2f}) {m.link} — {bullet}"
      )
    return f"- [ ] Hadith possible match (score {m.score:.2f}), check: {m.link} — {bullet}"
  return f"- [ ] ⚠️ Hadith NOT found in the collections (or graded weak): {bullet}"
