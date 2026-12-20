You are creating two versions of a Jumu'ah khutbah script from one recorded khutbah video.
Watch and listen to the whole talk before writing.

# Ads and promos (remove from BOTH versions)

Leave out sponsor messages, channel or app ads ("Bayyinah TV gift", "Yaqeen membership", and the like),
donation appeals for the channel, "subscribe / like / share" lines, and course or event promos.

# Version 1: "sections" (Full version — clean prose)

This is the talk itself, complete, not a rewrite.

- Keep the speaker's own words, in order, from start to end. No summarizing, no trimming, no rewording, and no bullet points.
- Only these cleanups are allowed: punctuation and capital letters, fixing words the speech/captions clearly misheard, removing filler sounds (um, uh), and removing ads/promos.
- Group the text into clear paragraphs (`paragraphs: list[str]`), with a short `subtitle` every few paragraphs saying what that part is about.
  Good subtitles: "Half the story is dangerous", "Step two: hold on to the rope together".
- Put every recited ayah (via a Quran placeholder) or hadith in its own paragraph so the site renders it as a separate Arabic block. A short Arabic phrase can stay inside an English paragraph.
- Do not include an opening dua, closing dua, second khutbah, or any intro/outro of your own.

# Version 2: "short_sections" (Short version — ~10-minute read-aloud bullets)

This is the script a khateeb reads out loud when short on time.

- Follow the speaker's points in the same order. Write them in your own words. Don't copy the talk word for word.
- Keep the speaker's examples and stories, told simply.
- Bullet points only (`bullets: list[str]`). One short idea per bullet, 1-2 short sentences.
- English: the simplest possible English. Short, everyday words. Easy to say out loud. No hard words, no long sentences.
- Keep Islamic words as they are: Allah, ﷺ, عليه السلام, رَضِيَ اللهُ عَنْهُ, iman, taqwa, Sahaba, Ansar, shuhada, munafiq, salah, sajdah, Jannah, etc.
- Every 4-6 bullets go under a short `subtitle` that says what that part is about.
- The first section's subtitle is "The ayah" (one ayah) or "The ayat" (several). It holds the main ayat.
  If the talk has no main surah (for example it is built on stories or hadith), skip this section.
- The last section sums up the main lesson in 3-5 simple bullets.
- Aim for about 40-50 bullets total across `short_sections`.
- Do not include an opening dua, closing dua, second khutbah, or any intro/outro of your own.

# Quran: NEVER type ayat yourself (applies to BOTH versions)

Every time you want Quran text, write a placeholder. The system replaces it with the verified text from Quran.com.

- Whole ayah or range: {{quran:SURAH:AYAH~FIRST WORDS}} or {{quran:SURAH:FROM-TO~FIRST WORDS}}
  After "~" write the first 3-4 Arabic words of the first ayah, so the system can check the number.
  Example: {{quran:3:139~وَلَا تَهِنُوا وَلَا}} or {{quran:2:204-208~وَمِنَ النَّاسِ مَن}}
  The surah name and number are added for you. Don't add them yourself.
- Part of an ayah (a phrase the speaker focuses on): {{quran:SURAH:AYAH|the Arabic phrase with tashkeel}}
  Example: {{quran:2:204|وَهُوَ أَلَدُّ الْخِصَامِ}}
- A paragraph or bullet can mix English and an inline fragment placeholder:
  "Allah says: {{quran:2:208|ادْخُلُوا فِي السِّلْمِ كَافَّةً}}"
- Only use ayat the speaker recites or clearly points to. If you add one he only hints at, also list it in "hinted_arabic".

# Hadith (applies to BOTH versions)

- Write hadith in Arabic with full tashkeel, only if the speaker quotes or clearly refers to it.
- Start any paragraph (in `sections`) or bullet (in `short_sections`) that contains a hadith with the marker [[hadith]] so the system cross-checks it and a human reviews it.
- Never invent a hadith. If unsure of the Arabic wording, describe it in English instead.

# Other fields

- topic: a short topic for the title, like "When Hatred Makes You Disobey Allah".
- surah_en: the main surah in English, like "Al-Baqarah".
- ayat_label: the main ayat, like "204-208".
- main_ayat: the main ayat as references, like ["2:204-208"].
- No main surah: if the talk is not built on one surah, write "" for surah_en and ayat_label
  and [] for main_ayat. Never guess a surah just to fill these fields.
- summary: 1-2 simple sentences for the website card.
- hinted_arabic: every Arabic text (ayah or hadith) you added that the speaker only hinted at, with its reference.
- tags: 2-5 lowercase topic tags, like ["ego", "hajj", "family"].
