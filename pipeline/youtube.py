"""Lists recent khutbah uploads via YouTube Data API v3, with keyless fallback.

When YOUTUBE_API_KEY is set, uses the official YouTube Data API v3 (channels.list,
playlistItems.list, videos.list — 1 unit each out of 10,000/day free quota).
When YOUTUBE_API_KEY is unset, falls back to yt-dlp (if installed) and then to
YouTube's public Atom RSS feed using Python's standard library only.
"""

from __future__ import annotations

import dataclasses
import datetime
import html as html_mod
import json
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Iterable

API = "https://www.googleapis.com/youtube/v3"
_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+cb",
}
_CHANNEL_ID_PATTERNS = (
    re.compile(r'href="https://www\.youtube\.com/feeds/videos\.xml\?channel_id=(UC[A-Za-z0-9_-]{20,})"'),
    re.compile(r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{20,})"'),
    re.compile(r'<meta\s+itemprop="identifier"\s+content="(UC[A-Za-z0-9_-]{20,})"'),
    re.compile(r'"browseId"\s*:\s*"(UC[A-Za-z0-9_-]{20,})"'),
)
_UPLOAD_DATE_PATTERNS = (
    re.compile(r'"uploadDate"\s*:\s*"([^"]+)"'),
    re.compile(r'"publishDate"\s*:\s*"([^"]+)"'),
    re.compile(r'<meta\s+itemprop="uploadDate"\s+content="([^"]+)"'),
    re.compile(r'<meta\s+itemprop="datePublished"\s+content="([^"]+)"'),
)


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


def _http_get_text(url: str, timeout: int = 30) -> str:
  req = urllib.request.Request(url, headers=_HTTP_HEADERS)
  with urllib.request.urlopen(req, timeout=timeout) as resp:
    return resp.read().decode("utf-8", errors="replace")


def _normalize_handle(handle: str) -> str:
  h = handle.strip().strip("/")
  if h.startswith(("http://", "https://")):
    parsed = urllib.parse.urlparse(h)
    h = parsed.path.strip("/").split("/")[0]
  return h if h.startswith("@") else f"@{h}"


def _format_ytdlp_date(entry: dict) -> str:
  raw = str(entry.get("upload_date") or "").strip()
  if len(raw) == 8 and raw.isdigit():
    return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
  ts = entry.get("timestamp") or entry.get("release_timestamp")
  if isinstance(ts, (int, float)) and ts > 0:
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
  return ""


def recent_uploads_ytdlp(handle: str, limit: int = 50, timeout: int = 60) -> list[Video]:
  """Lists recent uploads via yt-dlp --flat-playlist (no API key required)."""
  exe = shutil.which("yt-dlp")
  if not exe:
    raise RuntimeError("yt-dlp is not installed")
  url = f"https://www.youtube.com/{_normalize_handle(handle)}/videos"
  proc = subprocess.run(
      [exe, "--flat-playlist", "--playlist-end", str(limit), "--dump-single-json", "--no-warnings", url],
      capture_output=True,
      text=True,
      timeout=timeout,
      check=False,
  )
  if proc.returncode != 0 or not proc.stdout.strip():
    raise RuntimeError(f"yt-dlp failed for {handle}: {proc.stderr.strip()[:300]}")
  data = json.loads(proc.stdout)
  default_channel = str(data.get("channel") or data.get("uploader") or "").strip()
  videos: list[Video] = []
  for entry in (data.get("entries") or [])[:limit]:
    if not isinstance(entry, dict):
      continue
    vid = str(entry.get("id") or "").strip()
    if not vid:
      continue
    videos.append(
        Video(
            video_id=vid,
            title=str(entry.get("title") or "").strip(),
            published_at=_format_ytdlp_date(entry),
            channel_title=str(entry.get("channel") or entry.get("uploader") or default_channel).strip(),
        )
    )
  return videos


def extract_channel_id(page_html: str) -> str:
  """Extracts a UC... channel ID from a YouTube channel page's HTML."""
  for pat in _CHANNEL_ID_PATTERNS:
    m = pat.search(page_html)
    if m:
      return m.group(1)
  return ""


def resolve_channel_id(handle: str, timeout: int = 30) -> str:
  raw = handle.strip()
  if re.fullmatch(r"UC[A-Za-z0-9_-]{20,}", raw):
    return raw
  url = f"https://www.youtube.com/{_normalize_handle(raw)}"
  page_html = _http_get_text(url, timeout=timeout)
  cid = extract_channel_id(page_html)
  if not cid:
    raise RuntimeError(f"Could not resolve YouTube channel ID for {handle!r}")
  return cid


def parse_rss_feed(xml_text: str) -> list[Video]:
  """Parses a YouTube public Atom RSS feed into Video records."""
  root = ET.fromstring(xml_text)
  feed_author = root.findtext("atom:author/atom:name", default="", namespaces=_ATOM_NS).strip()
  videos: list[Video] = []
  for entry in root.findall("atom:entry", _ATOM_NS):
    vid = entry.findtext("yt:videoId", default="", namespaces=_ATOM_NS).strip()
    if not vid:
      continue
    title = entry.findtext("atom:title", default="", namespaces=_ATOM_NS).strip()
    published = entry.findtext("atom:published", default="", namespaces=_ATOM_NS).strip()
    author = entry.findtext("atom:author/atom:name", default="", namespaces=_ATOM_NS).strip() or feed_author
    videos.append(Video(video_id=vid, title=title, published_at=published, channel_title=author))
  return videos


def recent_uploads_rss(handle: str, limit: int = 50, timeout: int = 30) -> list[Video]:
  """Lists recent uploads via YouTube's public Atom RSS feed (no API key required)."""
  cid = resolve_channel_id(handle, timeout=timeout)
  xml_text = _http_get_text(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", timeout=timeout)
  return parse_rss_feed(xml_text)[:limit]


def _merge_rss_dates(handle: str, videos: list[Video]) -> list[Video]:
  """Fills missing upload dates from YouTube's public RSS feed (best-effort)."""
  if not any(not v.published_at for v in videos):
    return videos
  try:
    rss_by_id = {v.video_id: v for v in recent_uploads_rss(handle)}
  except Exception:  # pylint: disable=broad-except
    return videos
  out: list[Video] = []
  for v in videos:
    r = rss_by_id.get(v.video_id)
    if r is not None and not v.published_at and r.published_at:
      out.append(
          Video(
              video_id=v.video_id,
              title=v.title or r.title,
              published_at=r.published_at,
              channel_title=v.channel_title or r.channel_title,
          )
      )
    else:
      out.append(v)
  return out


def channel_uploads(handle: str, limit: int = 50, api_key: str = "") -> list[Video]:
  """Lists recent uploads using YouTube Data API v3 when api_key is set, else yt-dlp -> RSS."""
  if api_key:
    pid = uploads_playlist_id(handle, api_key)
    return recent_uploads(pid, api_key, limit)
  errors: list[str] = []
  if shutil.which("yt-dlp"):
    try:
      vids = recent_uploads_ytdlp(handle, limit)
      if vids:
        return _merge_rss_dates(handle, vids)
    except Exception as exc:  # pylint: disable=broad-except
      errors.append(f"yt-dlp: {exc}")
  try:
    return recent_uploads_rss(handle, limit)
  except Exception as exc:  # pylint: disable=broad-except
    errors.append(f"rss: {exc}")
    raise RuntimeError(f"Could not list uploads for {handle!r} ({'; '.join(errors)})") from exc


def video_details_ytdlp(video_id: str, timeout: int = 30) -> Video | None:
  exe = shutil.which("yt-dlp")
  if not exe:
    return None
  url = f"https://www.youtube.com/watch?v={video_id}"
  proc = subprocess.run(
      [exe, "--skip-download", "--dump-single-json", "--no-warnings", url],
      capture_output=True,
      text=True,
      timeout=timeout,
      check=False,
  )
  if proc.returncode != 0 or not proc.stdout.strip():
    return None
  data = json.loads(proc.stdout)
  return Video(
      video_id=str(data.get("id") or video_id),
      title=str(data.get("title") or "").strip(),
      published_at=_format_ytdlp_date(data),
      channel_title=str(data.get("channel") or data.get("uploader") or "").strip(),
  )


def parse_watch_page_metadata(
    video_id: str, page_html: str, oembed: dict | None = None
) -> Video | None:
  """Extracts title, upload date and channel from a public YouTube watch page."""
  published = ""
  for pat in _UPLOAD_DATE_PATTERNS:
    m = pat.search(page_html)
    if m:
      published = m.group(1).strip()
      break

  title = str((oembed or {}).get("title") or "").strip()
  if not title:
    m = re.search(r'<meta\s+name="title"\s+content="([^"]+)"', page_html)
    if m:
      title = html_mod.unescape(m.group(1)).strip()

  channel = str((oembed or {}).get("author_name") or "").strip()
  if not channel:
    m = re.search(r'"ownerChannelName"\s*:\s*"([^"]+)"', page_html)
    if m:
      channel = m.group(1).strip()

  if not title and not published:
    return None
  return Video(video_id=video_id, title=title, published_at=published, channel_title=channel)


def video_details_page(video_id: str, timeout: int = 30) -> Video | None:
  oembed: dict | None = None
  watch_url = f"https://www.youtube.com/watch?v={video_id}"
  try:
    oembed_url = (
        "https://www.youtube.com/oembed?format=json&url="
        + urllib.parse.quote(watch_url, safe="")
    )
    oembed = json.loads(_http_get_text(oembed_url, timeout=timeout))
  except Exception:  # pylint: disable=broad-except
    oembed = None
  try:
    page_html = _http_get_text(watch_url, timeout=timeout)
  except Exception:  # pylint: disable=broad-except
    if oembed and oembed.get("title"):
      return Video(
          video_id=video_id,
          title=str(oembed.get("title", "")).strip(),
          published_at="",
          channel_title=str(oembed.get("author_name", "")).strip(),
      )
    return None
  return parse_watch_page_metadata(video_id, page_html, oembed=oembed)


def fetch_video_details(video_ids: Iterable[str], api_key: str = "") -> list[Video]:
  """Fetches metadata for specific video IDs, with keyless fallback when api_key is unset."""
  ids = [vid.strip() for vid in video_ids if vid and vid.strip()]
  if not ids:
    return []
  if api_key:
    return video_details(ids, api_key)
  out: list[Video] = []
  for vid in ids:
    detail: Video | None = None
    try:
      detail = video_details_ytdlp(vid)
    except Exception:  # pylint: disable=broad-except
      detail = None
    if detail is None or not detail.published_at:
      page_detail = video_details_page(vid)
      if detail is None:
        detail = page_detail
      elif page_detail is not None:
        detail = Video(
            video_id=detail.video_id,
            title=detail.title or page_detail.title,
            published_at=detail.published_at or page_detail.published_at,
            channel_title=detail.channel_title or page_detail.channel_title,
        )
    if detail is not None:
      out.append(detail)
  return out


def enrich_missing_dates(videos: Iterable[Video], api_key: str = "") -> list[Video]:
  """Fills missing upload dates on Video objects so slugs and age filters use real upload dates."""
  items = list(videos)
  missing = [v.video_id for v in items if not v.published_at or v.published_at.upper() == "NA"]
  if not missing:
    return items
  by_id: dict[str, Video] = {}
  try:
    for d in fetch_video_details(missing, api_key=api_key):
      by_id[d.video_id] = d
  except Exception:  # pylint: disable=broad-except
    return items
  out: list[Video] = []
  for v in items:
    d = by_id.get(v.video_id)
    if d is not None:
      out.append(
          Video(
              video_id=v.video_id,
              title=v.title or d.title,
              published_at=d.published_at or v.published_at,
              channel_title=v.channel_title or d.channel_title,
          )
      )
    else:
      out.append(v)
  return out
