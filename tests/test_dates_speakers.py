"""Tests for upload dates, speaker parsing, no-surah khutbahs and fix_dates."""

import datetime
import json
import pathlib
import tempfile
import unittest

from pipeline import assemble
from pipeline import config as cfg
from pipeline import fix_dates
from pipeline import lint
from pipeline import run_weekly
from pipeline import youtube

ROOT = pathlib.Path(__file__).resolve().parent.parent
YAQEEN = cfg.Channel(handle="@y", name="Yaqeen Institute", speaker="Various")
BAYYINAH = cfg.Channel(handle="@b", name="Bayyinah Institute", speaker="Nouman Ali Khan")


class UploadDateTest(unittest.TestCase):

  TODAY = datetime.date(2026, 12, 1)

  def test_iso_and_ytdlp_formats(self):
    self.assertEqual(assemble.upload_date("2026-11-21T18:00:05Z", self.TODAY),
                     datetime.date(2026, 11, 21))
    self.assertEqual(assemble.upload_date("20261114", self.TODAY), datetime.date(2026, 11, 14))

  def test_falls_back_to_run_date(self):
    self.assertEqual(assemble.upload_date("", self.TODAY), self.TODAY)
    self.assertEqual(assemble.upload_date("NA", self.TODAY), self.TODAY)

  def test_slug_and_front_matter_use_upload_date(self):
    video = youtube.Video("abc", "Topic | Khutbah", "2026-11-21T18:00:05Z")
    slug, date = run_weekly.slug_and_date(video, "Leaders vs Followers", self.TODAY)
    self.assertEqual(slug, "2026-11-21-leaders-vs-followers")
    draft = {"topic": "T", "surah_en": "Al-Asr", "ayat_label": "1-3", "main_ayat": ["103:1-3"]}
    fm, _ = assemble.parse_frontmatter(assemble.render_file(
        draft, [], video=video, channel=BAYYINAH, date=date, version="full"))
    self.assertEqual(fm["date"], "2026-11-21")


class SpeakerTest(unittest.TestCase):

  def test_parses_title_patterns(self):
    cases = {
        "After the Elections | Khutbah by Sh. Mohammad Elshinawy": "Mohammad Elshinawy",
        "Leaders vs Followers (Allah Made You Powerful) | Khutbah By Ustadh Nouman Ali Khan":
            "Nouman Ali Khan",
        "Why The Early Muslims Loved Winter | LATEST Khutbah by Sh. Mohammad Elshinawy":
            "Mohammad Elshinawy",
        "Led by Desire | Khutbah by Dr. Omar Suleiman": "Omar Suleiman",
        "Gratitude - Friday Khutbah by Shaykh Yasir Qadhi (Full)": "Yasir Qadhi",
        "Patience | Jumuah Khutbah": "",
    }
    for title, want in cases.items():
      self.assertEqual(assemble.speaker_from_title(title), want, title)

  def test_various_uses_title_then_channel(self):
    self.assertEqual(assemble.resolve_speaker(YAQEEN, "X | Khutbah by Sh. Mohammad Elshinawy"),
                     "Mohammad Elshinawy")
    self.assertEqual(assemble.resolve_speaker(YAQEEN, "Patience | Jumuah Khutbah"),
                     "Yaqeen Institute")

  def test_named_speaker_is_kept(self):
    self.assertEqual(assemble.resolve_speaker(BAYYINAH, "X | Khutbah by Someone Else"),
                     "Nouman Ali Khan")

  def test_render_never_writes_various(self):
    video = youtube.Video("abc", "X | Khutbah by Sh. Mohammad Elshinawy", "2026-11-21T00:00:00Z")
    draft = {"topic": "T", "surah_en": "", "ayat_label": ""}
    fm, _ = assemble.parse_frontmatter(assemble.render_file(
        draft, [], video=video, channel=YAQEEN, date=datetime.date(2026, 11, 21), version="full"))
    self.assertEqual(fm["speaker"], "Mohammad Elshinawy")

  def test_repo_content_has_no_various_speaker(self):
    for d in ("khutbahs", "short"):
      for p in (ROOT / "content" / d).glob("*.md"):
        fm, _ = assemble.parse_frontmatter(p.read_text(encoding="utf-8"))
        self.assertNotIn(fm.get("speaker", "").lower(), assemble.PLACEHOLDER_SPEAKERS, p.name)


class NoSurahTest(unittest.TestCase):

  DRAFT = {"topic": "When Strength and Self-Discipline Join Forces", "surah_en": "",
           "ayat_label": "", "main_ayat": []}

  def test_title_and_front_matter(self):
    self.assertEqual(assemble.title_for(self.DRAFT),
                     "Khutbah: When Strength and Self-Discipline Join Forces")
    video = youtube.Video("teykwhbzshY", "t", "2026-11-21T00:00:00Z")
    fm, _ = assemble.parse_frontmatter(assemble.render_file(
        self.DRAFT, [], video=video, channel=YAQEEN, date=datetime.date(2026, 11, 21),
        version="full"))
    self.assertEqual((fm["surah"], fm["ayat"], fm["mainAyat"]), ("", "", []))

  def test_lint_allows_no_ayah_section(self):
    sections = [{"subtitle": f"Story {i}", "bullets": ["a", "b", "c", "d", "e"]} for i in range(8)]
    d = dict(self.DRAFT, sections=sections, short_sections=sections)
    self.assertEqual(lint.lint(d), [])
    d["surah_en"] = "Al-Asr"
    self.assertIn("The ayah", "\n".join(lint.lint(d)))

  def test_repo_file_has_empty_surah_keys(self):
    for d in ("khutbahs", "short"):
      p = ROOT / "content" / d / "2026-12-01-when-strength-and-self-discipline-join-forces.md"
      fm, _ = assemble.parse_frontmatter(p.read_text(encoding="utf-8"))
      self.assertEqual((fm["surah"], fm["ayat"]), ("", ""), p)


class FixDatesTest(unittest.TestCase):

  FILE = (
      '---\ntitle: "Khutbah: T"\nvideoId: "{vid}"\nvideoTitle: "date: not this"\n'
      'date: "2026-12-01"\ndraft: false\n---\n\ndate: "body stays"\n'
  )

  def _repo(self, td):
    root = pathlib.Path(td)
    for d in fix_dates.CONTENT_DIRS:
      (root / d).mkdir(parents=True)
    (root / "content/khutbahs/2026-12-01-a.md").write_text(self.FILE.format(vid="AAA"), "utf-8")
    (root / "content/short/2026-12-01-a.md").write_text(self.FILE.format(vid="AAA"), "utf-8")
    (root / "content/khutbahs/2026-12-01-b.md").write_text(self.FILE.format(vid="BBB"), "utf-8")
    (root / "data").mkdir()
    (root / "data/done.json").write_text(json.dumps(
        {"AAA": {"date": "2026-12-01", "slug": "2026-12-01-a"}}), "utf-8")
    (root / "map.txt").write_text("# id date\nAAA 20261121\nZZZ 2026-01-01\n", "utf-8")
    return root

  def test_mapping(self):
    self.assertEqual(fix_dates.read_mapping("# c\nAAA 20261121\nBBB NA\nCCC 2026-11-14\n"),
                     {"AAA": "2026-11-21", "CCC": "2026-11-14"})

  def test_dry_run_then_apply(self):
    with tempfile.TemporaryDirectory() as td:
      root = self._repo(td)
      before = {p: p.read_text("utf-8") for p in root.rglob("*") if p.is_file()}
      args = ["--root", str(root), "--mapping", str(root / "map.txt")]
      self.assertEqual(fix_dates.main(args), 0)
      self.assertEqual({p: p.read_text("utf-8") for p in before}, before)  # dry run

      fix_dates.main(args + ["--apply"])
      full = (root / "content/khutbahs/2026-12-01-a.md").read_text("utf-8")
      self.assertEqual(full, self.FILE.format(vid="AAA").replace(
          'date: "2026-12-01"', 'date: "2026-11-21"'))
      self.assertIn('date: "2026-11-21"', (root / "content/short/2026-12-01-a.md").read_text("utf-8"))
      self.assertIn('date: "2026-12-01"', (root / "content/khutbahs/2026-12-01-b.md").read_text("utf-8"))
      done = json.loads((root / "data/done.json").read_text("utf-8"))
      self.assertEqual(done["AAA"], {"date": "2026-11-21", "slug": "2026-12-01-a"})
      # Never renames files.
      self.assertEqual(sorted(p.name for p in (root / "content/khutbahs").iterdir()),
                       ["2026-12-01-a.md", "2026-12-01-b.md"])


if __name__ == "__main__":
  unittest.main()
