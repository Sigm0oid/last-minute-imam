"""Loads config.toml and resolves repo paths."""

from __future__ import annotations

import dataclasses
import json
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTENT_FULL = ROOT / "content" / "khutbahs"
CONTENT_SHORT = ROOT / "content" / "short"
DONE_FILE = ROOT / "data" / "done.json"
PROMPT_DIR = ROOT / "pipeline" / "prompt"
CACHE_DIR = ROOT / ".cache"

DEFAULT_HADITH_COLLECTIONS = (
    "bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik",
)
DEFAULT_HADITH_MIN_SCORE = 0.8


@dataclasses.dataclass
class Channel:
  handle: str
  name: str
  speaker: str
  permission: str = "PENDING"

  @property
  def granted(self) -> bool:
    return self.permission.strip().upper().startswith("GRANTED")


@dataclasses.dataclass
class Config:
  site_name: str
  site_url: str
  model: str
  media_resolution: str
  max_new_per_run: int
  lookback: int
  title_include: str
  title_exclude: str
  quran_script: str
  channels: list[Channel]
  every_n_weeks: int = 1
  latest_per_channel: int = 3
  max_age_days: int = 0  # 0 = no age limit
  hadith_collections: list[str] = dataclasses.field(
      default_factory=lambda: list(DEFAULT_HADITH_COLLECTIONS)
  )
  hadith_min_score: float = DEFAULT_HADITH_MIN_SCORE


def load_config(path: pathlib.Path | None = None) -> Config:
  path = path or ROOT / "config.toml"
  raw = tomllib.loads(path.read_text(encoding="utf-8"))
  p = raw.get("pipeline", {})
  h = raw.get("hadith", {})
  return Config(
      site_name=raw["site"]["name"],
      site_url=raw["site"]["url"].rstrip("/"),
      model=p.get("model", "gemini-3.8-flash"),
      media_resolution=p.get("media_resolution", "low"),
      max_new_per_run=int(p.get("max_new_per_run", 3)),
      lookback=int(p.get("lookback", 50)),
      title_include=p.get("title_include", r"(?i)\bkh?[uo]tbah?\b"),
      title_exclude=p.get("title_exclude", ""),
      quran_script=p.get("quran_script", "imlaei"),
      channels=[Channel(**c) for c in raw.get("channels", [])],
      every_n_weeks=max(1, int(p.get("every_n_weeks", 1))),
      latest_per_channel=max(1, int(p.get("latest_per_channel", 3))),
      max_age_days=max(0, int(p.get("max_age_days", 0))),
      hadith_collections=list(h.get("collections", DEFAULT_HADITH_COLLECTIONS)),
      hadith_min_score=float(h.get("min_score", DEFAULT_HADITH_MIN_SCORE)),
  )


def load_done() -> dict:
  if DONE_FILE.exists():
    return json.loads(DONE_FILE.read_text(encoding="utf-8"))
  return {}


def save_done(done: dict) -> None:
  DONE_FILE.parent.mkdir(parents=True, exist_ok=True)
  DONE_FILE.write_text(
      json.dumps(done, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
      encoding="utf-8",
  )
