"""Lists recent khutbah uploads with the official YouTube Data API v3.

Quota: channels.list, playlistItems.list and videos.list cost 1 unit each.
The free quota is 10,000 units/day, so a weekly run costs almost nothing.
"""

from __future__ import annotations

import dataclasses
import datetime
import re
from typing import Iterable

API = "https://www.googleapis.com/youtube/v3"


@dataclasses.dataclass
class Video:
  video_id: str
  title: str
  published_at: str  # ISO 8601
  channel_title: str = ""

  @property
  def url(self) -> str:
    return f"https://www.youtube.com/watch?v={self.video_id}"


def _get(path: str, params: dict, api_key: str) -> dict:
  import requests  # pylint: disable=g-import-not-at-top

  resp = requests.get(f"{API}/{path}", params={**params, "key": api_key}, timeout=30)
  if resp.status_code != 200:
    raise RuntimeError(f"YouTube API {path} failed: {resp.status_code} {resp.text[:300]}")
  return resp.json()


def uploads_playlist_id(handle: str, api_key: str) -> str:
  data = _get("channels", {"part": "contentDetails", "forHandle": handle}, api_key)
  items = data.get("items") or []
  if not items:
    raise RuntimeError(f"No YouTube channel found for handle {handle!r}")
  return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def recent_uploads(playlist_id: str, api_key: str, limit: int = 50) -> list[Video]:
  videos: list[Video] = []
  page_token = None
  while len(videos) < limit:
    params = {
        "part": "snippet,contentDetails",
        "playlistId": playlist_id,
        "maxResults": min(50, limit - len(videos)),
    }
    if page_token:
      params["pageToken"] = page_token
    data = _get("playlistItems", params, api_key)
    for item in data.get("items", []):
      sn, cd = item["snippet"], item["contentDetails"]
      videos.append(
          Video(
              video_id=cd["videoId"],
              title=sn.get("title", ""),
              published_at=cd.get("videoPublishedAt") or sn.get("publishedAt", ""),
              channel_title=sn.get("channelTitle", ""),
          )
      )
    page_token = data.get("nextPageToken")
    if not page_token:
      break
  return videos


def video_details(video_ids: Iterable[str], api_key: str) -> list[Video]:
  ids = ",".join(video_ids)
  data = _get("videos", {"part": "snippet", "id": ids}, api_key)
  return [
      Video(
          video_id=it["id"],
          title=it["snippet"]["title"],
          published_at=it["snippet"]["publishedAt"],
          channel_title=it["snippet"].get("channelTitle", ""),
      )
      for it in data.get("items", [])
  ]


def filter_by_age(videos: Iterable[Video], max_age_days: int,
                  now: datetime.datetime | None = None) -> list[Video]:
  """Drops videos published more than max_age_days ago. 0 keeps everything.

  Videos with a missing or unreadable date are kept, so nothing is lost silently.
  """
  videos = list(videos)
  if max_age_days <= 0:
    return videos
  now = now or datetime.datetime.now(datetime.timezone.utc)
  cutoff = now - datetime.timedelta(days=max_age_days)
  out = []
  for v in videos:
    try:
      published = datetime.datetime.fromisoformat(v.published_at.replace("Z", "+00:00"))
    except ValueError:
      out.append(v)
      continue
    if published.tzinfo is None:
      published = published.replace(tzinfo=datetime.timezone.utc)
    if published >= cutoff:
      out.append(v)
  return out


def filter_khutbahs(videos: Iterable[Video], include: str, exclude: str = "") -> list[Video]:
  inc = re.compile(include)
  exc = re.compile(exclude) if exclude else None
  out = []
  for v in videos:
    if v.title in ("Private video", "Deleted video"):
      continue
    if not inc.search(v.title):
      continue
    if exc and exc.search(v.title):
      continue
    out.append(v)
  return out
