"""Weekly entry point.

  python -m pipeline.run_weekly                     # normal weekly run (GitHub Actions)
  python -m pipeline.run_weekly --dry-run           # only list new videos, no Gemini calls
  python -m pipeline.run_weekly --video-id XYZ      # draft one specific video
  python -m pipeline.run_weekly --video-id XYZ --transcript talk.txt   # use your own transcript

Needs YOUTUBE_API_KEY and GEMINI_API_KEY in the environment.
"""

from __future__ import annotations

import argparse
import datetime
import os
import pathlib
import sys

from pipeline import assemble
from pipeline import config as cfg
from pipeline import hadith as hadith_mod
from pipeline import lint as lint_mod
from pipeline import quran
from pipeline import youtube


def existing_video_ids(content_dir: pathlib.Path | None = None) -> set[str]:
  """Collects videoId values already present in content/khutbahs/*.md front matter."""
  folder = content_dir or cfg.CONTENT_FULL
  ids: set[str] = set()
  if not folder.exists():
    return ids
  for p in folder.glob("*.md"):
    fm, _ = assemble.parse_frontmatter(p.read_text(encoding="utf-8"))
    vid = fm.get("videoId")
    if isinstance(vid, str) and vid.strip():
      ids.add(vid.strip())
  return ids


def find_candidates(conf: cfg.Config, done: dict, api_key: str, allow_pending: bool,
                    log, seen_ids: set[str] | None = None) -> list[tuple[cfg.Channel, youtube.Video]]:
  known = set(done) | (seen_ids or set())
  found = []
  for ch in conf.channels:
    if not ch.granted and not allow_pending:
      log(f"- Skipped {ch.name}: permission is {ch.permission!r} (needs GRANTED)")
      continue
    pid = youtube.uploads_playlist_id(ch.handle, api_key)
    uploads = youtube.recent_uploads(pid, api_key, conf.lookback)
    vids = youtube.filter_khutbahs(
        youtube.filter_by_age(uploads, conf.max_age_days), conf.title_include, conf.title_exclude
    )
    latest = vids[:conf.latest_per_channel]
    for v in latest:
      status = "done" if v.video_id in known else "NEW"
      log(f"- {ch.name}: `{v.video_id}` {v.title} ({status})")
    found += [(ch, v) for v in latest if v.video_id not in known]
  found.sort(key=lambda cv: cv[1].published_at, reverse=True)
  return found


def channel_for(conf: cfg.Config, video: youtube.Video) -> cfg.Channel:
  for ch in conf.channels:
    if ch.name.lower() in video.channel_title.lower() or video.channel_title.lower() in ch.name.lower():
      return ch
  return cfg.Channel(handle="", name=video.channel_title or "Unknown", speaker="Unknown")


def fill_sections(sections: list[dict], source, surahs: list[int] = (),
                  hadith: list[str] = ()) -> tuple[list[dict], list[str]]:
  """Cross-checks typed Arabic, then fills Quran placeholders.

  Hadith bullets skip the typed-Arabic check: they are not Quran, a human
  verifies them from the PR checklist.
  """
  out, problems = [], []
  skip = set(hadith)
  for s in sections:
    bullets = []
    for b in s["bullets"]:
      if b not in skip:
        b, probs = quran.verify_typed_arabic(b, source, surahs)
        problems += probs
      text, probs = quran.fill(b, source, surahs)
      bullets.append(text)
      problems += probs
    out.append({"subtitle": s["subtitle"], "bullets": bullets})
  return out, problems


def check_hadith_bullets(
    bullets: list[str],
    collections: hadith_mod.CollectionSet | list[hadith_mod.Collection] | None,
    min_score: float = cfg.DEFAULT_HADITH_MIN_SCORE,
) -> list[str]:
  """Cross-checks hadith bullets and formats PR checklist lines."""
  return [
      hadith_mod.format_check(h, hadith_mod.check(h, collections, min_score=min_score))
      for h in bullets
  ]


def slug_and_date(video: youtube.Video, topic: str,
                  today: datetime.date) -> tuple[str, datetime.date]:
  """The khutbah's date is the video's upload date (run date only if unknown).

  Existing files are never renamed, so their URLs stay the same; only new
  files get the upload date as their slug prefix.
  """
  date = assemble.upload_date(video.published_at, today)
  return assemble.make_slug(date, topic), date


def off_week(conf: cfg.Config, today: datetime.date) -> bool:
  """True when a scheduled run should skip because of every_n_weeks."""
  if conf.every_n_weeks <= 1 or os.environ.get("GITHUB_EVENT_NAME") != "schedule":
    return False
  return today.isocalendar().week % conf.every_n_weeks != 0


def main(argv: list[str] | None = None) -> int:
  ap = argparse.ArgumentParser()
  ap.add_argument("--dry-run", action="store_true")
  ap.add_argument("--video-id", default="")
  ap.add_argument("--transcript", type=pathlib.Path)
  ap.add_argument("--allow-pending", action="store_true",
                  help="Also use channels without GRANTED permission (private testing only).")
  ap.add_argument("--limit", type=int)
  ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("pr_body.md"))
  args = ap.parse_args(argv)

  conf = cfg.load_config()
  done = cfg.load_done()

  report: list[str] = ["## Latest khutbahs found", ""]
  log = lambda s: (report.append(s), print(s))  # noqa: E731

  today = datetime.date.today()
  if not args.video_id and off_week(conf, today):
    log(f"Off week (runs every {conf.every_n_weeks} weeks, this is ISO week "
        f"{today.isocalendar().week}). Nothing to do.")
    _write_outputs(args.out, report, [], 0)
    return 0

  if not args.video_id and not args.allow_pending and not any(ch.granted for ch in conf.channels):
    for ch in conf.channels:
      log(f"- Skipped {ch.name}: permission is {ch.permission!r} (needs GRANTED)")
    log("\nNo channels with GRANTED permission in config.toml. Nothing to do.")
    _write_outputs(args.out, report, [], 0)
    return 0

  yt_key = os.environ.get("YOUTUBE_API_KEY", "")
  if not yt_key:
    print("YOUTUBE_API_KEY is not set", file=sys.stderr)
    return 2

  if args.video_id:
    vids = youtube.video_details([args.video_id], yt_key)
    if not vids:
      print(f"Video {args.video_id} not found", file=sys.stderr)
      return 2
    candidates = [(channel_for(conf, vids[0]), vids[0])]
    log(f"- Forced: `{vids[0].video_id}` {vids[0].title}")
  else:
    candidates = find_candidates(
        conf, done, yt_key, args.allow_pending, log, seen_ids=existing_video_ids()
    )

  candidates = candidates[: args.limit or conf.max_new_per_run]
  if not candidates or args.dry_run:
    log("" if candidates else "\nNothing new this week.")
    _write_outputs(args.out, report, [], 0)
    return 0

  if not os.environ.get("GEMINI_API_KEY"):
    print("GEMINI_API_KEY is not set", file=sys.stderr)
    return 2

  from pipeline import draft as draft_mod  # pylint: disable=g-import-not-at-top

  source = quran.QuranComSource(conf.quran_script, cfg.CACHE_DIR)
  hadith_collections: hadith_mod.CollectionSet | None = None
  titles = []
  failed = []
  transcript = args.transcript.read_text(encoding="utf-8") if args.transcript else None

  for ch, video in candidates:
    report += ["", f"## {video.title}", "", f"Video: {video.url}", ""]
    print(f"Drafting {video.video_id} {video.title} ...")
    try:
      d = draft_mod.generate(
          video_url=video.url, video_title=video.title,
          speaker=assemble.resolve_speaker(ch, video.title), model=conf.model,
          media_resolution=conf.media_resolution, transcript=transcript,
      )
    except Exception as e:  # pylint: disable=broad-except
      # One bad video (private, too long, quota) must not lose the others.
      # It is not added to done.json, so the next run tries it again.
      report += [f"**Failed, will retry next run:** {e}"]
      print(f"  failed: {e}", file=sys.stderr)
      failed.append(video.video_id)
      continue
    warnings = lint_mod.lint(d)
    surahs = quran.surahs_in(d)

    full, hadith_full = assemble.strip_hadith_marks(d["sections"])
    short, hadith_short = assemble.strip_hadith_marks(d.get("short_sections") or [])
    full, probs_full = fill_sections(full, source, surahs, hadith_full)
    short, probs_short = fill_sections(short, source, surahs, hadith_short)

    slug, date = slug_and_date(video, d["topic"], today)
    cfg.CONTENT_FULL.mkdir(parents=True, exist_ok=True)
    (cfg.CONTENT_FULL / f"{slug}.md").write_text(
        assemble.render_file(d, full, video=video, channel=ch, date=date, version="full"),
        encoding="utf-8")
    if short:
      cfg.CONTENT_SHORT.mkdir(parents=True, exist_ok=True)
      (cfg.CONTENT_SHORT / f"{slug}.md").write_text(
          assemble.render_file(d, short, video=video, channel=ch, date=date, version="short"),
          encoding="utf-8")

    done[video.video_id] = {
        "title": video.title, "slug": slug, "main_ayat": d.get("main_ayat", []),
        "date": date.isoformat(), "channel": ch.name,
    }
    titles.append(d["topic"])

    n_full = sum(len(s["bullets"]) for s in full)
    n_short = sum(len(s["bullets"]) for s in short)
    report += [
        f"**{assemble.title_for(d)}**", "",
        f"- Files: `content/khutbahs/{slug}.md` ({n_full} bullets), `content/short/{slug}.md` ({n_short} bullets)",
        f"- Main ayat: {', '.join(d.get('main_ayat', []))}",
        "- Subtitles: " + " · ".join(s["subtitle"] for s in full), "",
        "### Please check before merging", "",
    ]
    hadith_items = list(dict.fromkeys(hadith_full + hadith_short))
    if hadith_items and hadith_collections is None:
      try:
        hadith_collections = hadith_mod.load_collections(
            conf.hadith_collections, cache_dir=cfg.CACHE_DIR / "hadith"
        )
      except Exception:  # pylint: disable=broad-except
        hadith_collections = hadith_mod.CollectionSet([], failed=conf.hadith_collections)

    checks = (
        [f"- [ ] Hinted Arabic: {h}" for h in d.get("hinted_arabic", [])]
        + check_hadith_bullets(hadith_items, hadith_collections, min_score=conf.hadith_min_score)
        + [f"- [ ] {p}" for p in dict.fromkeys(probs_full + probs_short)]
        + [f"- [ ] Lint: {w}" for w in warnings]
    )
    report += checks or ["- Nothing flagged. Still read the Arabic once."]

  cfg.save_done(done)
  _write_outputs(args.out, report, titles, len(titles))
  # Fail the job (GitHub emails you) only when nothing at all could be drafted.
  return 1 if failed and not titles else 0


def _write_outputs(out: pathlib.Path, report: list[str], titles: list[str], count: int) -> None:
  out.write_text("\n".join(report) + "\n", encoding="utf-8")
  gh = os.environ.get("GITHUB_OUTPUT")
  if gh:
    with open(gh, "a", encoding="utf-8") as f:
      f.write(f"count={count}\n")
      f.write(f"titles={' / '.join(titles)[:200]}\n")
      f.write(f"date={datetime.date.today().isoformat()}\n")


if __name__ == "__main__":
  sys.exit(main())
