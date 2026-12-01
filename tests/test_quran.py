import unittest

from pipeline import quran


class FakeSource:
  VERSES = {
      (2, 204): "وَمِنَ النَّاسِ مَن يُعْجِبُكَ قَوْلُهُ فِي الْحَيَاةِ الدُّنْيَا وَيُشْهِدُ اللَّهَ عَلَىٰ مَا فِي قَلْبِهِ وَهُوَ أَلَدُّ الْخِصَامِ",
      (2, 205): "وَإِذَا تَوَلَّىٰ سَعَىٰ فِي الْأَرْضِ لِيُفْسِدَ فِيهَا وَيُهْلِكَ الْحَرْثَ وَالنَّسْلَ ۗ وَاللَّهُ لَا يُحِبُّ الْفَسَادَ",
  }

  def ayah(self, surah, ayah):
    return self.VERSES[(surah, ayah)]

  def verses(self, surah):
    return {a: t for (s, a), t in self.VERSES.items() if s == surah}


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


class CrossCheckTest(unittest.TestCase):
  """The model gets the words right but the number or spelling slightly wrong."""

  def test_fragment_with_wrong_ayah_number_is_fixed(self):
    # Words are from 2:205, model said 2:204.
    text, notes = quran.fill("{{quran:2:204|وَاللَّهُ لَا يُحِبُّ الْفَسَادَ}}", FakeSource())
    self.assertEqual(text, "وَاللَّهُ لَا يُحِبُّ الْفَسَادَ")
    self.assertEqual(len(notes), 1)
    self.assertIn("Fixed reference", notes[0])
    self.assertIn("2:205", notes[0])

  def test_fragment_with_a_typo_is_fixed(self):
    # Missing letter in يعجبك (يعجك) on top of no tashkeel.
    text, notes = quran.fill("{{quran:2:204|ومن الناس من يعجك قوله}}", FakeSource())
    self.assertEqual(text, "وَمِنَ النَّاسِ مَن يُعْجِبُكَ قَوْلُهُ")
    self.assertIn("Fixed spelling", notes[0])

  def test_fragment_too_different_is_flagged(self):
    text, notes = quran.fill("{{quran:2:204|إِنَّ اللَّهَ غَفُورٌ رَحِيمٌ}}", FakeSource())
    self.assertEqual(text, "إِنَّ اللَّهَ غَفُورٌ رَحِيمٌ")
    self.assertIn("not found", notes[0])

  def test_range_check_words_shift_wrong_range(self):
    # Model says 2:205-206 but the first words are from 2:204.
    text, notes = quran.fill("{{quran:2:205-206~وَمِنَ النَّاسِ مَن}}", FakeSource())
    self.assertTrue(text.startswith("وَمِنَ النَّاسِ"))
    self.assertTrue(text.endswith("– البقرة: 204-205"))
    self.assertIn("Fixed reference", notes[0])

  def test_range_check_words_ok(self):
    text, notes = quran.fill("{{quran:2:204-205~ومن الناس من}}", FakeSource())
    self.assertEqual(notes, [])
    self.assertTrue(text.endswith("– البقرة: 204-205"))

  def test_typed_arabic_is_swapped_for_verified_text(self):
    bullet = "Allah says: وهو الد الخصام. Think about it."
    text, notes = quran.verify_typed_arabic(bullet, FakeSource(), [2])
    self.assertEqual(text, "Allah says: وَهُوَ أَلَدُّ الْخِصَامِ. Think about it.")
    self.assertIn("2:204", notes[0])

  def test_typed_arabic_not_in_quran_is_flagged(self):
    text, notes = quran.verify_typed_arabic("He said: اللهم اغفر لنا ذنوبنا كلها", FakeSource(), [2])
    self.assertIn("اللهم اغفر", text)
    self.assertIn("not found", notes[0])

  def test_honorifics_and_placeholders_are_left_alone(self):
    bullet = "The Prophet صلى الله عليه وسلم said {{quran:2:204|وهو الد الخصام}}"
    self.assertEqual(quran.verify_typed_arabic(bullet, FakeSource(), [2]), (bullet, []))

  def test_surahs_in_draft(self):
    d = {"main_ayat": ["2:204-208"], "hinted_arabic": ["3:102 ..."],
         "sections": [{"subtitle": "x", "bullets": ["{{quran:24:11}}"]}]}
    self.assertEqual(quran.surahs_in(d), [2, 24, 3])


if __name__ == "__main__":
  unittest.main()
