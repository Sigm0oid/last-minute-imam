import datetime
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from pipeline import assemble
from pipeline import config as cfg
from pipeline import lint
from pipeline import run_weekly
from pipeline import youtube

INCLUDE = r"(?i)\bkh?[uo]tbah?\b"
EXCLUDE = r"(?i)\b(highlights?|shorts?|clip|trailer)\b"


def v(title, vid="x", published="2026-11-14T00:00:00Z", channel=""):
  return youtube.Video(video_id=vid, title=title, published_at=published, channel_title=channel)


class FilterTest(unittest.TestCase):

  def test_spellings(self):
    titles = ["A | Khutbah by NAK", "B | khutba", "C | Khotba", "D | khotbah", "E | Friday talk"]
    got = [x.title[0] for x in youtube.filter_khutbahs([v(t) for t in titles], INCLUDE, EXCLUDE)]
    self.assertEqual(got, ["A", "B", "C", "D"])

  def test_excludes_highlights(self):
    got = youtube.filter_khutbahs([v("X | Khutbah Highlights | NAK")], INCLUDE, EXCLUDE)
    self.assertEqual(got, [])


class AgeFilterTest(unittest.TestCase):

  NOW = datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)

  def _v(self, vid, published):
    return youtube.Video(video_id=vid, title="Khutbah", published_at=published)

  def test_zero_keeps_everything(self):
    vids = [self._v("old", "2020-01-01T00:00:00Z")]
    self.assertEqual(youtube.filter_by_age(vids, 0, self.NOW), vids)

  def test_drops_older_than_limit(self):
    vids = [self._v("new", "2026-11-20T00:00:00Z"), self._v("old", "2026-08-01T00:00:00Z"),
            self._v("nodate", "")]
    got = [x.video_id for x in youtube.filter_by_age(vids, 30, self.NOW)]
    self.assertEqual(got, ["new", "nodate"])


class KeylessYoutubeTest(unittest.TestCase):

  RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
  <author><name>Bayyinah Institute</name></author>
  <entry>
    <yt:videoId>vid123</yt:videoId>
    <title>New Khutbah | Khutbah by Ustadh Nouman Ali Khan</title>
    <published>2026-12-11T17:00:00+00:00</published>
    <author><name>Bayyinah Institute</name></author>
  </entry>
</feed>
"""

  def test_extract_channel_id(self):
    html = '<link rel="alternate" href="https://www.youtube.com/feeds/videos.xml?channel_id=UC1234567890abcdefghij">'
    self.assertEqual(youtube.extract_channel_id(html), "UC1234567890abcdefghij")
    html2 = '{"externalId":"UCabcdefghij1234567890"}'
    self.assertEqual(youtube.extract_channel_id(html2), "UCabcdefghij1234567890")

  def test_parse_rss_feed(self):
    vids = youtube.parse_rss_feed(self.RSS_XML)
    self.assertEqual(len(vids), 1)
    self.assertEqual(vids[0].video_id, "vid123")
    self.assertEqual(vids[0].published_at, "2026-12-11T17:00:00+00:00")
    self.assertEqual(vids[0].channel_title, "Bayyinah Institute")

  def test_parse_watch_page_metadata(self):
    page = '<meta itemprop="uploadDate" content="2026-12-04T15:00:00-06:00"><meta name="title" content="Test &amp; Khutbah">'
    vid = youtube.parse_watch_page_metadata("abc", page, oembed={"author_name": "Yaqeen Institute"})
    self.assertIsNotNone(vid)
    self.assertEqual(vid.title, "Test & Khutbah")
    self.assertEqual(vid.published_at, "2026-12-04T15:00:00-06:00")
    self.assertEqual(vid.channel_title, "Yaqeen Institute")

  def test_channel_uploads_falls_back_to_rss_without_api_key(self):
    expected = [v("Khutbah A", "idA")]
    with mock.patch("pipeline.youtube.shutil.which", return_value="/usr/bin/yt-dlp"), \
         mock.patch("pipeline.youtube.recent_uploads_ytdlp", side_effect=RuntimeError("blocked")), \
         mock.patch("pipeline.youtube.recent_uploads_rss", return_value=expected) as rss_mock:
      got = youtube.channel_uploads("@bayyinah", limit=50, api_key="")
    self.assertEqual(got, expected)
    rss_mock.assert_called_once_with("@bayyinah", 50)

  def test_channel_uploads_merges_rss_dates_into_ytdlp_results(self):
    ytdlp_vids = [v("Khutbah A", "idA", published="")]
    rss_vids = [v("Khutbah A", "idA", published="2026-12-18T17:00:00+00:00", channel="Bayyinah")]
    with mock.patch("pipeline.youtube.shutil.which", return_value="/usr/bin/yt-dlp"), \
         mock.patch("pipeline.youtube.recent_uploads_ytdlp", return_value=ytdlp_vids), \
         mock.patch("pipeline.youtube.recent_uploads_rss", return_value=rss_vids):
      got = youtube.channel_uploads("@bayyinah", limit=50, api_key="")
    self.assertEqual(got[0].published_at, "2026-12-18T17:00:00+00:00")
    self.assertEqual(got[0].channel_title, "Bayyinah")

  def test_enrich_missing_dates_fills_blank_dates(self):
    raw = [v("No Date Khutbah", "id1", published=""), v("Has Date", "id2", published="2026-12-01")]
    detail = v("No Date Khutbah", "id1", published="2026-12-12", channel="Bayyinah Institute")
    with mock.patch("pipeline.youtube.fetch_video_details", return_value=[detail]) as fetch_mock:
      got = youtube.enrich_missing_dates(raw, api_key="")
    fetch_mock.assert_called_once_with(["id1"], api_key="")
    self.assertEqual(got[0].published_at, "2026-12-12")
    self.assertEqual(got[1].published_at, "2026-12-01")


class AssembleTest(unittest.TestCase):

  DRAFT = {
      "topic": "Tawbah, a Gift From Allah",
      "surah_en": "Al-Baqarah",
      "ayat_label": "30-38",
      "main_ayat": ["2:30", "2:37"],
      "summary": "S",
      "tags": ["tawbah"],
      "sections": [{
          "subtitle": "Opening story",
          "paragraphs": ["First paragraph of the talk.", "[[hadith]] حديث", "Closing thought."],
      }],
      "short_sections": [{
          "subtitle": "The ayat",
          "bullets": ["First point.", "[[hadith]] حديث", "Third point."],
      }],
  }

  def test_title_and_slug(self):
    self.assertEqual(assemble.title_for(self.DRAFT), "Khutbah: Tawbah, a Gift From Allah (Al-Baqarah 30-38)")
    self.assertEqual(assemble.make_slug(datetime.date(2026, 11, 20), "Tawbah: a Gift!"),
                     "2026-11-20-tawbah-a-gift")

  def test_render_full_is_prose_without_fixed_khutbah_wrappers(self):
    sections, hadith = assemble.strip_hadith_marks(self.DRAFT["sections"])
    self.assertEqual(hadith, ["حديث"])
    ch = cfg.Channel(handle="@b", name="Bayyinah Institute", speaker="Nouman Ali Khan")
    out = assemble.render_file(self.DRAFT, sections, video=v("t", "abc"), channel=ch,
                               date=datetime.date(2026, 11, 20), version="full")
    fm, body = assemble.parse_frontmatter(out)
    self.assertEqual(fm["videoId"], "abc")
    self.assertEqual(fm["date"], "2026-11-20")
    self.assertEqual(fm["version"], "full")
    self.assertFalse(fm["draft"])
    self.assertTrue(body.startswith("# Khutbah: Tawbah, a Gift From Allah\n\n### Opening story\n\n"))
    self.assertIn("First paragraph of the talk.\n\nحديث\n\nClosing thought.", body)
    self.assertNotIn("\n## Opening\n", body)
    self.assertNotIn("## First khutbah", body)
    self.assertNotIn("## Second khutbah", body)
    self.assertNotIn("[[hadith]]", body)
    self.assertNotIn("\n- ", body)

  def test_render_short_is_bullets_without_fixed_khutbah_wrappers(self):
    sections, hadith = assemble.strip_hadith_marks(self.DRAFT["short_sections"])
    self.assertEqual(hadith, ["حديث"])
    ch = cfg.Channel(handle="@b", name="Bayyinah Institute", speaker="Nouman Ali Khan")
    out = assemble.render_file(self.DRAFT, sections, video=v("t", "abc"), channel=ch,
                               date=datetime.date(2026, 11, 20), version="short")
    fm, body = assemble.parse_frontmatter(out)
    self.assertEqual(fm["version"], "short")
    self.assertTrue(body.startswith("# Khutbah: Tawbah, a Gift From Allah\n\n### The ayat\n\n"))
    self.assertIn("- First point.\n- حديث\n- Third point.", body)
    self.assertNotIn("\n## Opening\n", body)
    self.assertNotIn("## First khutbah", body)
    self.assertNotIn("## Second khutbah", body)
    self.assertNotIn("[[hadith]]", body)


class LintTest(unittest.TestCase):

  def test_flags_full_promo_and_short_rules(self):
    d = {
        "sections": [{"subtitle": "Story", "paragraphs": ["Please subscribe for more videos."]}],
        "short_sections": [{"subtitle": "Intro", "bullets": ["Please subscribe", "وَهُوَ", "ok", "fine"]}],
    }
    msgs = "\n".join(lint.lint(d))
    self.assertIn("[full] ERROR promo", msgs)
    self.assertIn("[short] first section should be 'The ayah'", msgs)
    self.assertIn("[short] ERROR promo", msgs)

  def test_full_prose_allows_long_paragraphs_and_non_ayah_start(self):
    long_para = " ".join(["word"] * 80) + " nevertheless"
    full = [{"subtitle": "The carnival outside the masjid", "paragraphs": [long_para]}]
    short = [{"subtitle": "The ayah", "bullets": ["{{quran:2:204|وَهُوَ أَلَدُّ}}", "b", "c", "d"]}]
    short += [{"subtitle": f"Part {i}", "bullets": ["a", "b", "c", "d", "e"]} for i in range(7)]
    d = {"sections": full, "short_sections": short}
    self.assertEqual(lint.lint(d), [])


class ConfigTest(unittest.TestCase):

  def test_repo_config_loads(self):
    conf = cfg.load_config()
    self.assertTrue(conf.channels)
    self.assertGreaterEqual(conf.every_n_weeks, 1)
    self.assertEqual(conf.lookback, 50)
    self.assertGreaterEqual(conf.latest_per_channel, 1)
    self.assertGreaterEqual(conf.max_age_days, 0)
    self.assertFalse(cfg.Channel("h", "n", "s", "PENDING").granted)
    self.assertTrue(cfg.Channel("h", "n", "s", "granted 2026-12-01").granted)


class CadenceTest(unittest.TestCase):

  def _conf(self, n):
    conf = cfg.load_config()
    conf.every_n_weeks = n
    return conf

  def test_every_two_weeks_only_on_schedule(self):
    odd, even = datetime.date(2026, 11, 30), datetime.date(2026, 12, 7)  # ISO weeks 49, 50
    with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "schedule"}):
      self.assertTrue(run_weekly.off_week(self._conf(2), odd))
      self.assertFalse(run_weekly.off_week(self._conf(2), even))
      self.assertFalse(run_weekly.off_week(self._conf(1), odd))
    with mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "workflow_dispatch"}):
      self.assertFalse(run_weekly.off_week(self._conf(2), odd))


class WeeklyGuardTest(unittest.TestCase):

  def test_skips_cleanly_when_no_granted_channels_and_no_api_key(self):
    conf = cfg.load_config()
    conf.channels = [cfg.Channel("@test", "Test", "Speaker", "PENDING")]
    with tempfile.TemporaryDirectory() as td:
      out = pathlib.Path(td) / "pr.md"
      env = {k: v for k, v in os.environ.items() if k not in ("YOUTUBE_API_KEY", "GEMINI_API_KEY", "GITHUB_EVENT_NAME")}
      with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(cfg, "load_config", return_value=conf):
        code = run_weekly.main(["--out", str(out)])
      self.assertEqual(code, 0)
      self.assertIn("No channels with GRANTED permission", out.read_text(encoding="utf-8"))

  def test_dry_run_works_without_youtube_or_gemini_api_keys(self):
    conf = cfg.load_config()
    conf.channels = [cfg.Channel("@test", "Test Channel", "Speaker", "GRANTED 2026-12-01")]
    uploads = [v("Fresh Friday Khutbah", "fresh123", published="2026-12-18")]
    with tempfile.TemporaryDirectory() as td:
      out = pathlib.Path(td) / "pr.md"
      env = {k: v for k, v in os.environ.items() if k not in ("YOUTUBE_API_KEY", "GEMINI_API_KEY", "GITHUB_EVENT_NAME")}
      with mock.patch.dict(os.environ, env, clear=True), \
           mock.patch.object(cfg, "load_config", return_value=conf), \
           mock.patch.object(cfg, "load_done", return_value={}), \
           mock.patch.object(run_weekly, "existing_video_ids", return_value=set()), \
           mock.patch("pipeline.youtube.channel_uploads", return_value=uploads):
        code = run_weekly.main(["--dry-run", "--out", str(out)])
      self.assertEqual(code, 0)
      text = out.read_text(encoding="utf-8")
      self.assertIn("fresh123", text)
      self.assertIn("Dry run complete", text)

  def test_missing_gemini_key_writes_actionable_report(self):
    conf = cfg.load_config()
    conf.channels = [cfg.Channel("@test", "Test Channel", "Speaker", "GRANTED 2026-12-01")]
    uploads = [v("Fresh Friday Khutbah", "fresh123", published="2026-12-18")]
    with tempfile.TemporaryDirectory() as td:
      out = pathlib.Path(td) / "pr.md"
      env = {k: v for k, v in os.environ.items() if k not in ("YOUTUBE_API_KEY", "GEMINI_API_KEY", "GITHUB_EVENT_NAME")}
      with mock.patch.dict(os.environ, env, clear=True), \
           mock.patch.object(cfg, "load_config", return_value=conf), \
           mock.patch.object(cfg, "load_done", return_value={}), \
           mock.patch.object(run_weekly, "existing_video_ids", return_value=set()), \
           mock.patch("pipeline.youtube.channel_uploads", return_value=uploads):
        code = run_weekly.main(["--out", str(out)])
      self.assertEqual(code, 2)
      self.assertIn("GEMINI_API_KEY is not set", out.read_text(encoding="utf-8"))

  def test_existing_video_ids_reads_content_frontmatter(self):
    ids = run_weekly.existing_video_ids()
    self.assertIn("yyU0J2JjjcQ", ids)
    self.assertIn("bNhh8kJljL8", ids)
    self.assertIn("rQcj09k6TIw", ids)


if __name__ == "__main__":
  unittest.main()
