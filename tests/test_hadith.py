import json
import pathlib
import tempfile
import unittest
from unittest import mock

import requests

from pipeline import config as cfg
from pipeline import hadith
from pipeline import run_weekly

FIXTURE_PATH = pathlib.Path(__file__).resolve().parent / "fixtures" / "hadith_sample.json"


def _load_fixture_collections() -> list[hadith.Collection]:
  raw = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
  return [hadith.collection_from_data(name, data) for name, data in raw.items()]


class NormalizeTest(unittest.TestCase):

  def test_strips_tashkeel_tatweel_punctuation_and_unifies_letters(self):
    raw = "«إِنَّمَا\u0640 الْأَعْمَالُ بِالنِّيَّاتِ، وَأَمَّا\u0670 إِذَا آمَنَ ٱلْمُؤْمِنُ؛ بِئْرٌ وَهُدًى وَصَلَاةٌ!»"
    got = hadith.normalize(raw)
    self.assertEqual(got, "انما الاعمال بالنيات واما اذا امن المومن بير وهدي وصلاه")

  def test_strips_quranic_annotation_marks(self):
    raw = "بِسْمِ\u06D6 اللَّهِ\u06ED"
    self.assertEqual(hadith.normalize(raw), "بسم الله")

  def test_extract_arabic_skips_english_and_honorifics(self):
    bullet = "The Prophet ﷺ said (Umar رَضِيَ اللهُ عَنْهُ reported): «إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ» — actions are by intentions."
    self.assertEqual(hadith.normalize(hadith.extract_arabic(bullet)), "انما الاعمال بالنيات")


class MatchTest(unittest.TestCase):

  @classmethod
  def setUpClass(cls):
    cls.collections = _load_fixture_collections()

  def test_exact_quote_bukhari_1(self):
    m = hadith.find("«إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»", self.collections)
    self.assertIsNotNone(m)
    self.assertEqual(m.status, "found")
    self.assertEqual(m.collection, "bukhari")
    self.assertEqual(m.collection_name, "Sahih al-Bukhari")
    self.assertEqual(m.number, "1")
    self.assertEqual(m.grade, "Sahih")
    self.assertFalse(m.is_weak)
    self.assertEqual(m.score, 1.0)
    self.assertEqual(m.link, "https://sunnah.com/bukhari:1")
    self.assertIn("الأَعْمَالُ", m.text.replace("الْأَعْمَالُ", "الأَعْمَالُ"))

  def test_short_two_word_hadith_muslim_55a(self):
    m = hadith.find("The Prophet ﷺ said: «الدِّينُ النَّصِيحَةُ».", self.collections)
    self.assertIsNotNone(m)
    self.assertEqual(m.status, "found")
    self.assertEqual(m.collection, "muslim")
    self.assertEqual(m.number, "55a")
    self.assertEqual(m.grade, "Sahih")
    self.assertEqual(m.link, "https://sunnah.com/muslim:55a")

  def test_partial_quote_without_tashkeel_inside_longer_hadith(self):
    # Quote from the end of Bukhari 6018 with no tashkeel and plain alefs.
    bullet = "The Prophet ﷺ said: من كان يومن بالله واليوم الاخر فليقل خيرا او ليصمت"
    m = hadith.find(bullet, self.collections)
    self.assertIsNotNone(m)
    self.assertEqual(m.status, "found")
    self.assertEqual(m.collection, "bukhari")
    self.assertEqual(m.number, "6018")
    self.assertGreaterEqual(m.score, 0.95)
    self.assertEqual(m.link, "https://sunnah.com/bukhari:6018")

  def test_possible_match_between_05_and_min_score(self):
    # Altered wording from Bukhari 6018 that lands in the 0.5..0.8 "possible" band.
    bullet = "من كان يومن بالله واليوم الاخر فعليه ان يتكلم بالصدق والحق دائما"
    m = hadith.find(bullet, self.collections, min_score=0.8)
    self.assertIsNotNone(m)
    self.assertEqual(m.status, "possible")
    self.assertGreaterEqual(m.score, 0.5)
    self.assertLess(m.score, 0.8)
    line = hadith.format_check(bullet, hadith.CheckResult(status=m.status, match=m))
    self.assertIn("Hadith possible match", line)
    self.assertIn("https://sunnah.com/bukhari:6018", line)

  def test_unrelated_text_not_found(self):
    bullet = "ذهب الولد الصغير إلى الحديقة الخضراء صباح يوم الجمعة ليلعب بالكرة"
    self.assertIsNone(hadith.find(bullet, self.collections))
    res = hadith.check(bullet, self.collections)
    self.assertEqual(res.status, "not_found")
    line = hadith.format_check(bullet, res)
    self.assertIn("⚠️ Hadith NOT found in the collections (or graded weak):", line)

  def test_weak_grade_is_flagged(self):
    bullet = "نَهَى رَسُولُ اللَّهِ أَنْ نَسْتَقْبِلَ الْقِبْلَتَيْنِ بِبَوْلٍ أَوْ غَائِطٍ"
    res = hadith.check(bullet, self.collections)
    self.assertEqual(res.status, "found")
    self.assertIsNotNone(res.match)
    self.assertEqual(res.match.collection, "abudawud")
    self.assertEqual(res.match.number, "10")
    self.assertEqual(res.match.grade, "Daif")
    self.assertTrue(res.match.is_weak)
    line = hadith.format_check(bullet, res)
    self.assertIn("⚠️ Hadith NOT found in the collections (or graded weak):", line)
    self.assertIn("Sunan Abi Dawud 10", line)
    self.assertIn("grade: Daif", line)
    self.assertIn("https://sunnah.com/abudawud:10", line)

  def test_weak_grade_detector(self):
    for g in ("Daif", "Da'if", "Very Daif", "Mawdu", "Mawdu'", "Munkar", "Weak", "Fabricated", "Batil", "Shadh"):
      self.assertTrue(hadith.is_weak_grade(g), msg=f"expected weak for {g!r}")
    for g in ("Sahih", "Hasan", "Hasan Sahih", "Sahih Lighairihi", "unknown", ""):
      self.assertFalse(hadith.is_weak_grade(g), msg=f"expected non-weak for {g!r}")


class NetworkAndCacheTest(unittest.TestCase):

  def test_network_error_returns_unavailable_without_crashing(self):
    with tempfile.TemporaryDirectory() as td:
      cache_dir = pathlib.Path(td)
      with mock.patch("pipeline.hadith.requests.get", side_effect=requests.ConnectionError("offline")):
        cols = hadith.load_collections(["bukhari", "muslim"], cache_dir=cache_dir)
      self.assertTrue(cols.unavailable)
      res = hadith.check("«إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»", cols)
      self.assertEqual(res.status, "unavailable")
      line = hadith.format_check("«إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»", res)
      self.assertEqual(
          line, "- [ ] Hadith check unavailable (verify on sunnah.com): «إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»"
      )

  def test_caches_downloaded_edition_and_reuses_cache(self):
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    fake_resp = mock.Mock()
    fake_resp.json.return_value = fixture["ara-bukhari"]
    fake_resp.raise_for_status.return_value = None

    with tempfile.TemporaryDirectory() as td:
      cache_dir = pathlib.Path(td)
      with mock.patch("pipeline.hadith.requests.get", return_value=fake_resp) as get_mock:
        cols1 = hadith.load_collections(["bukhari"], cache_dir=cache_dir)
        self.assertEqual(get_mock.call_count, 1)
        self.assertTrue((cache_dir / "ara-bukhari.json").exists())
        self.assertEqual(len(cols1), 1)

      # Second load must read from cache without touching requests.get.
      with mock.patch("pipeline.hadith.requests.get", side_effect=AssertionError("should use cache")):
        cols2 = hadith.load_collections(["bukhari"], cache_dir=cache_dir)
      m = hadith.find("«إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»", cols2)
      self.assertIsNotNone(m)
      self.assertEqual(m.number, "1")


class ConfigAndWeeklyIntegrationTest(unittest.TestCase):

  def test_config_loads_hadith_section(self):
    conf = cfg.load_config()
    self.assertEqual(
        conf.hadith_collections,
        ["bukhari", "muslim", "abudawud", "tirmidhi", "nasai", "ibnmajah", "malik"],
    )
    self.assertAlmostEqual(conf.hadith_min_score, 0.8)

  def test_check_hadith_bullets_formats_all_states(self):
    cols = _load_fixture_collections()
    lines = run_weekly.check_hadith_bullets(
        [
            "The Prophet ﷺ said: «إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ»",
            "نَهَى رَسُولُ اللَّهِ أَنْ نَسْتَقْبِلَ الْقِبْلَتَيْنِ بِبَوْلٍ أَوْ غَائِطٍ",
            "ذهب الولد الصغير إلى الحديقة الخضراء صباح يوم الجمعة",
        ],
        cols,
    )
    self.assertIn("Hadith found: Sahih al-Bukhari 1 (grade: Sahih", lines[0])
    self.assertIn("https://sunnah.com/bukhari:1", lines[0])
    self.assertIn("⚠️ Hadith NOT found in the collections (or graded weak):", lines[1])
    self.assertIn("grade: Daif", lines[1])
    self.assertIn("⚠️ Hadith NOT found in the collections (or graded weak):", lines[2])


if __name__ == "__main__":
  unittest.main()
