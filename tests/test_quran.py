import unittest

from pipeline import quran


class FakeSource:
  VERSES = {
      (2, 204): "وَمِنَ النَّاسِ مَن يُعْجِبُكَ قَوْلُهُ فِي الْحَيَاةِ الدُّنْيَا وَيُشْهِدُ اللَّهَ عَلَىٰ مَا فِي قَلْبِهِ وَهُوَ أَلَدُّ الْخِصَامِ",
      (2, 205): "وَإِذَا تَوَلَّىٰ سَعَىٰ فِي الْأَرْضِ لِيُفْسِدَ فِيهَا وَيُهْلِكَ الْحَرْثَ وَالنَّسْلَ ۗ وَاللَّهُ لَا يُحِبُّ الْفَسَادَ",
  }

  def ayah(self, surah, ayah):
    return self.VERSES[(surah, ayah)]


class TablesTest(unittest.TestCase):

  def test_114_surahs_6236_ayat(self):
    self.assertEqual(len(quran.SURAH_NAMES_AR), 114)
    self.assertEqual(len(quran.AYAH_COUNTS), 114)
    self.assertEqual(sum(quran.AYAH_COUNTS), 6236)

  def test_known_names(self):
    self.assertEqual(quran.SURAH_NAMES_AR[1], "البقرة")
    self.assertEqual(quran.SURAH_NAMES_AR[2], "آل عمران")
    self.assertEqual(quran.SURAH_NAMES_AR[113], "الناس")
    self.assertEqual(quran.AYAH_COUNTS[1], 286)

  def test_validate(self):
    self.assertIsNone(quran.validate_ref(2, 204, 208))
    self.assertIsNotNone(quran.validate_ref(115, 1, 1))
    self.assertIsNotNone(quran.validate_ref(1, 1, 8))
    self.assertIsNotNone(quran.validate_ref(2, 10, 5))


class FillTest(unittest.TestCase):

  def test_full_range_gets_reference(self):
    text, probs = quran.fill("{{quran:2:204-205}}", FakeSource())
    self.assertEqual(probs, [])
    self.assertIn("أَلَدُّ الْخِصَامِ ۝ وَإِذَا", text)
    self.assertTrue(text.endswith("– البقرة: 204-205"))

  def test_single_ayah_reference(self):
    text, _ = quran.fill("Allah says: {{quran:2:204}}", FakeSource())
    self.assertTrue(text.startswith("Allah says: وَمِنَ"))
    self.assertTrue(text.endswith("– البقرة: 204"))

  def test_fragment_uses_verified_text(self):
    # Model forgot a shadda and wrote plain alef; we still find it and return the real text.
    text, probs = quran.fill("{{quran:2:204|وهو الد الخصام}}", FakeSource())
    self.assertEqual(probs, [])
    self.assertEqual(text, "وَهُوَ أَلَدُّ الْخِصَامِ")

  def test_fragment_not_found_is_reported(self):
    text, probs = quran.fill("{{quran:2:204|كلام غير موجود}}", FakeSource())
    self.assertEqual(text, "كلام غير موجود")
    self.assertEqual(len(probs), 1)

  def test_invalid_reference_is_reported(self):
    _, probs = quran.fill("{{quran:2:300}}", FakeSource())
    self.assertIn("286", probs[0])

  def test_text_without_placeholders_unchanged(self):
    self.assertEqual(quran.fill("Hello", FakeSource()), ("Hello", []))


if __name__ == "__main__":
  unittest.main()
