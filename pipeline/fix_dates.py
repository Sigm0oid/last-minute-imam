"""Sets each khutbah's `date` to its YouTube upload date.

Only the `date:` line of the front matter (content/khutbahs, content/short)
and the `date` field of data/done.json change. Files are never renamed, so
the site URLs stay the same.

  python scripts/fix_dates.py                       # dry run, asks yt-dlp for dates
  python scripts/fix_dates.py --mapping dates.txt   # dry run, dates from a file
  python scripts/fix_dates.py --apply               # write the changes

Mapping file: one video per line, `<videoId> <date>`, date as YYYYMMDD or
YYYY-MM-DD (the output of `yt-dlp --print "%(id)s %(upload_date)s"` works as is).
Blank lines and lines starting with # are ignored.
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import subprocess
import sys

from pipeline import assemble
from pipeline import config as cfg

CONTENT_DIRS = ("content/khutbahs", "content/short")
_DATE_LINE = re.compile(r"^date:.*$", re.MULTILINE)


def parse_date(text: str) -> str | None:
  text = text.strip()
  for fmt in ("%Y%m%d", "%Y-%m-%d"):
    try:
      return datetime.datetime.strptime(text, fmt).date().isoformat()
    except ValueError:
      pass
  return None


def read_mapping(text: str) -> dict[str, str]:
  out = {}
  for line in text.splitlines():
    parts = line.split()
    if len(parts) < 2 or parts[0].startswith("#"):
      continue
    date = parse_date(parts[1])
    if date:
      out[parts[0]] = date
  return out


def ytdlp_date(video_id: str) -> str | None:
  url = f"https://www.youtube.com/watch?v={video_id}"
  try:
    res = subprocess.run(
        ["yt-dlp", "--skip-download", "--print", "%(id)s %(upload_date)s", url],
        capture_output=True, text=True, timeout=120, check=False,
    )
  except (OSError, subprocess.TimeoutExpired) as e:
    print(f"  yt-dlp failed for {video_id}: {e}", file=sys.stderr)
    return None
  return read_mapping(res.stdout).get(video_id)


def content_files(root: pathlib.Path) -> list[tuple[pathlib.Path, str]]:
  """(path, videoId) for every content file that has a videoId."""
  out = []
  for d in CONTENT_DIRS:
    for p in sorted((root / d).glob("*.md")):
      fm, _ = assemble.parse_frontmatter(p.read_text(encoding="utf-8"))
      vid = fm.get("videoId")
      if isinstance(vid, str) and vid.strip():
        out.append((p, vid.strip()))
  return out


def set_date(text: str, date: str) -> str:
  """Rewrites only the date: line inside the front matter."""
  if not text.startswith("---"):
    return text
  end = text.find("\n---", 3)
  if end < 0:
    return text
  head, rest = text[:end], text[end:]
  new_line = f"date: {json.dumps(date)}"
  if _DATE_LINE.search(head):
    head = _DATE_LINE.sub(new_line, head, count=1)
  else:
    head += "\n" + new_line
  return head + rest


def fix(root: pathlib.Path, dates: dict[str, str], apply: bool, log=print) -> int:
  """Returns the number of changes (made, or that would be made)."""
  changes = 0
  for p, vid in content_files(root):
    date = dates.get(vid)
    if not date:
      continue
    old = p.read_text(encoding="utf-8")
    new = set_date(old, date)
    if new != old:
      changes += 1
      log(f"{p.relative_to(root)}: date -> {date}")
      if apply:
        p.write_text(new, encoding="utf-8")

  done_file = root / "data" / "done.json"
  if done_file.exists():
    done = json.loads(done_file.read_text(encoding="utf-8"))
    touched = False
    for vid, entry in done.items():
      date = dates.get(vid)
      if date and isinstance(entry, dict) and entry.get("date") != date:
        log(f"data/done.json {vid}: date {entry.get('date')} -> {date}")
        entry["date"] = date
        changes += 1
        touched = True
    if touched and apply:
      done_file.write_text(
          json.dumps(done, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
  return changes


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
  ap.add_argument("--apply", action="store_true", help="Write changes (default: dry run).")
  ap.add_argument("--mapping", type=pathlib.Path, help="File of '<videoId> <date>' lines.")
  ap.add_argument("--root", type=pathlib.Path, default=cfg.ROOT, help=argparse.SUPPRESS)
  args = ap.parse_args(argv)

  if args.mapping:
    dates = read_mapping(args.mapping.read_text(encoding="utf-8"))
  else:
    dates = {}
    ids = {vid for _, vid in content_files(args.root)}
    done_file = args.root / "data" / "done.json"
    if done_file.exists():
      ids |= set(json.loads(done_file.read_text(encoding="utf-8")))
    for vid in sorted(ids):
      date = ytdlp_date(vid)
      print(f"{vid} {date or 'NO DATE (skipped)'}")
      if date:
        dates[vid] = date

  n = fix(args.root, dates, args.apply)
  if not n:
    print("Nothing to change.")
  elif not args.apply:
    print(f"\nDry run: {n} change(s). Run again with --apply to write them.")
  else:
    print(f"\nWrote {n} change(s).")
  return 0


if __name__ == "__main__":
  sys.exit(main())
