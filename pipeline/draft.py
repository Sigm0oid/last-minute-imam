"""Asks Gemini for a structured khutbah draft from a YouTube URL (or a transcript)."""

from __future__ import annotations

import json
import os
import time

from pipeline import config as cfg


def build_prompt(video_title: str, speaker: str) -> str:
  rules = (cfg.PROMPT_DIR / "style_rules.md").read_text(encoding="utf-8")
  return (
      f"{rules}\n\n# This video\n\nTitle: {video_title}\nSpeaker: {speaker}\n\n"
      "Return only JSON that matches the schema."
  )


def _schema():
  # Imported lazily so tests and --dry-run work without the SDK installed.
  from pydantic import BaseModel  # pylint: disable=g-import-not-at-top

  class FullSection(BaseModel):
    subtitle: str
    paragraphs: list[str]

  class ShortSection(BaseModel):
    subtitle: str
    bullets: list[str]

  class Draft(BaseModel):
    topic: str
    surah_en: str
    ayat_label: str
    main_ayat: list[str]
    summary: str
    sections: list[FullSection]
    short_sections: list[ShortSection]
    hinted_arabic: list[str]
    tags: list[str]

  return Draft


def generate(
    *,
    video_url: str,
    video_title: str,
    speaker: str,
    model: str,
    media_resolution: str = "low",
    transcript: str | None = None,
    api_key: str | None = None,
    attempts: int = 3,
) -> dict:
  """Returns the draft as a dict (see _schema for the fields)."""
  from google import genai  # pylint: disable=g-import-not-at-top
  from google.genai import types  # pylint: disable=g-import-not-at-top

  client = genai.Client(api_key=api_key or os.environ["GEMINI_API_KEY"])
  prompt = build_prompt(video_title, speaker)

  if transcript:
    parts = [types.Part(text=f"Transcript of the talk:\n\n{transcript}"), types.Part(text=prompt)]
  else:
    parts = [types.Part(file_data=types.FileData(file_uri=video_url)), types.Part(text=prompt)]

  res = {
      "low": types.MediaResolution.MEDIA_RESOLUTION_LOW,
      "medium": types.MediaResolution.MEDIA_RESOLUTION_MEDIUM,
      "high": types.MediaResolution.MEDIA_RESOLUTION_HIGH,
  }.get(media_resolution, types.MediaResolution.MEDIA_RESOLUTION_LOW)

  gen_config = types.GenerateContentConfig(
      temperature=0.4,
      response_mime_type="application/json",
      response_schema=_schema(),
      media_resolution=res,
  )

  last_err: Exception | None = None
  for i in range(attempts):
    try:
      resp = client.models.generate_content(
          model=model,
          contents=[types.Content(role="user", parts=parts)],
          config=gen_config,
      )
      data = json.loads(resp.text)
      if not data.get("sections"):
        raise ValueError("model returned no sections")
      return data
    except Exception as e:  # pylint: disable=broad-except
      last_err = e
      time.sleep(5 * (i + 1))
  raise RuntimeError(f"Gemini draft failed after {attempts} attempts: {last_err}")
