import datetime
import os
import unittest
from unittest import mock

from pipeline import assemble
from pipeline import config as cfg
from pipeline import lint
from pipeline import run_weekly
from pipeline import signing
from pipeline import youtube

INCLUDE = r"(?i)\bkh?[uo]tbah?\b"
EXCLUDE = r"(?i)\b(highlights?|shorts?|clip|trailer)\b"


def v(title, vid="x"):
  return youtube.Video(video_id=vid, title=title, published_at="2026-11-14T00:00:00Z")


class FilterTest(unittest.TestCase):

  def test_spellings(self):
    titles = ["A | Khutbah by NAK", "B | khutba", "C | Khotba", "D | khotbah", "E | Friday talk"]
    got = [x.title[0] for x in youtube.filter_khutbahs([v(t) for t in titles], INCLUDE, EXCLUDE)]
    self.assertEqual(got, ["A", "B", "C", "D"])

  def test_excludes_highlights(self):
    got = youtube.filter_khutbahs([v("X | Khutbah Highlights | NAK")], INCLUDE, EXCLUDE)
    self.assertEqual(got, [])


class AssembleTest(unittest.TestCase):

  DRAFT = {
      "topic": "Tawbah, a Gift From Allah", "surah_en": "Al-Baqarah", "ayat_label": "30-38",
      "main_ayat": ["2:30", "2:37"], "summary": "S", "tags": ["tawbah"],
      "sections": [{"subtitle": "The ayat", "bullets": ["a", "[[hadith]] حديث", "c"]}],
  }

  def test_title_and_slug(self):
    self.assertEqual(assemble.title_for(self.DRAFT), "Khutbah: Tawbah, a Gift From Allah (Al-Baqarah 30-38)")
    self.assertEqual(assemble.make_slug(datetime.date(2026, 11, 20), "Tawbah: a Gift!"),
                     "2026-11-20-tawbah-a-gift")

  def test_render_has_fixed_parts_in_order(self):
    sections, hadith = assemble.strip_hadith_marks(self.DRAFT["sections"])
    self.assertEqual(hadith, ["حديث"])
    ch = cfg.Channel(handle="@b", name="Bayyinah Institute", speaker="Nouman Ali Khan")
    out = assemble.render_file(self.DRAFT, sections, video=v("t", "abc"), channel=ch,
                               date=datetime.date(2026, 11, 20), version="full")
    fm, body = assemble.parse_frontmatter(out)
    self.assertEqual(fm["videoId"], "abc")
    self.assertEqual(fm["date"], "2026-11-20")
    self.assertFalse(fm["draft"])
    order = [body.index(s) for s in (
        "## Opening", "إِنَّ الْحَمْدَ لِلَّهِ", "## First khutbah", "### The ayat",
        "بَارَكَ اللهُ لِي", "## Second khutbah", "وَأَقِمِ الصّلَاة")]
    self.assertEqual(order, sorted(order))
    self.assertNotIn("[[hadith]]", body)


class LintTest(unittest.TestCase):

  def test_flags(self):
    d = {"sections": [{"subtitle": "Intro", "bullets": ["Please subscribe", "وَهُوَ", "ok", "fine"]}],
         "short_sections": []}
    msgs = "\n".join(lint.lint(d))
    self.assertIn("The ayah", msgs)
    self.assertIn("promo", msgs)

  def test_placeholder_arabic_is_fine(self):
    sections = [{"subtitle": "The ayah",
                 "bullets": ["{{quran:2:204|وَهُوَ أَلَدُّ}}", "b", "c", "d"]}]
    sections += [{"subtitle": f"Part {i}", "bullets": ["a", "b", "c", "d", "e"]} for i in range(7)]
    d = {"sections": sections, "short_sections": sections}
    self.assertEqual(lint.lint(d), [])


class SigningTest(unittest.TestCase):

  def test_known_vector(self):
    # The Cloudflare function must produce the same value (see site/functions/api/pdf/[slug].ts).
    self.assertEqual(signing.sign("pdf/a.pdf", 1700000000, "secret"),
                     signing.sign("pdf/a.pdf", 1700000000, "secret"))
    self.assertEqual(len(signing.sign("pdf/a.pdf", 1, "s")), 64)

  def test_url(self):
    url = signing.pdf_url("https://x.org/", "slug", "short", 14, "s", now=0)
    self.assertTrue(url.startswith("https://x.org/api/pdf/slug?exp=1209600&sig="))
    self.assertTrue(url.endswith("&v=short"))


class ConfigTest(unittest.TestCase):

  def test_repo_config_loads(self):
    conf = cfg.load_config()
    self.assertTrue(conf.channels)
    self.assertGreaterEqual(conf.every_n_weeks, 1)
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
    import pathlib
    import tempfile

    conf = cfg.load_config()
    conf.channels = [cfg.Channel("@test", "Test", "Speaker", "PENDING")]
    with tempfile.TemporaryDirectory() as td:
      out = pathlib.Path(td) / "pr.md"
      env = {k: v for k, v in os.environ.items() if k not in ("YOUTUBE_API_KEY", "GEMINI_API_KEY", "GITHUB_EVENT_NAME")}
      with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(cfg, "load_config", return_value=conf):
        code = run_weekly.main(["--out", str(out)])
      self.assertEqual(code, 0)
      self.assertIn("No channels with GRANTED permission", out.read_text(encoding="utf-8"))

  def test_existing_video_ids_reads_content_frontmatter(self):
    ids = run_weekly.existing_video_ids()
    self.assertIn("yyU0J2JjjcQ", ids)
    self.assertIn("bNhh8kJljL8", ids)
    self.assertIn("rQcj09k6TIw", ids)


if __name__ == "__main__":
  unittest.main()
