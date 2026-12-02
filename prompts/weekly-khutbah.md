# Weekly khutbah run

This file is the full instruction set for the weekly khutbah run. An agent (Antigravity) runs it from my machine, where git and `gh` are already logged in to GitHub. To start a run, paste this into the agent:

> Clone https://github.com/Sigm0oid/last-minute-imam (or `git pull` on main if it's already cloned), open `prompts/weekly-khutbah.md`, and follow it exactly.

## Setup

- Repo: https://github.com/Sigm0oid/last-minute-imam
- Use the local git / `gh` login. Never ask for, create or store a token. If `gh auth status` fails, stop and tell me.
- Folders:
  - Full version: `content/khutbahs/`
  - Short version: `content/short/` (same file name as the full version)
- Everything about sources and limits comes from `config.toml` at the repo root. Don't hardcode channels or numbers.

## Step 1: find the new videos

- Read `config.toml`:
  - Sources: every `[[channels]]` block (`handle`, `name`, `speaker`, `permission`).
  - From `[pipeline]`: `lookback` (how many of the latest uploads to scan per channel), `latest_per_channel` (how many matching khutbahs to keep per channel), `max_age_days` (ignore videos older than this; 0 = no limit), `title_include` and `title_exclude` (title regexes), `max_new_per_run` (max new khutbahs in this run).
  - If a key is missing, use these defaults: lookback 50, latest_per_channel 3, max_age_days 0, max_new_per_run 3.
- For each channel, list its latest `lookback` uploads:
  `yt-dlp --flat-playlist --playlist-end <lookback> --print "%(id)s | %(upload_date)s | %(title)s" "https://www.youtube.com/<handle>/videos"`
  Allow network access for yt-dlp if it is blocked.
- Keep the titles that match `title_include` and don't match `title_exclude`. Python regex syntax, case-insensitive.
- If `max_age_days` > 0, drop videos older than that. Flat-playlist mode often prints `NA` for the date. In that case, get the date only for the matching videos with `yt-dlp --skip-download --print "%(id)s %(upload_date)s" <video URL>`. If you still can't get a date, keep the video and tell me.
- Keep the newest `latest_per_channel` per channel.
- Done log: the `videoId` in the front matter of the files in `content/khutbahs/`, plus the keys of `data/done.json`. Match on the video ID, not the title, because channels sometimes rename videos.
- Show me a table per channel: video ID, date, title, NEW or done, and the channel's `permission` value.
- Take the NEW videos, newest first, up to `max_new_per_run` in total. If there are none, tell me and stop.

## Step 2: get the talk

- Pull the English captions: `yt-dlp --write-auto-subs --sub-langs en --skip-download <video URL>`. If you get HTTP 429, retry one video at a time with `--sleep-subtitles 5`.
- Clean the caption file into plain text. Remove timestamps and the repeated lines that auto captions create.
- Read the whole talk before writing anything.
- Ads and promos, for every source: remove sponsor messages, channel or app ads ("Bayyinah TV gift", "Yaqeen membership", and the like), donation appeals for the channel, "subscribe / like / share" lines, and course or event promos. Do this in both versions. If you're not sure whether a part is an ad, keep it and tell me.
- Auto captions drop or garble the Arabic. Find each ayah and hadith the speaker recites, from context. For each ayah, confirm the surah and ayah number and copy the text from a reliable Quran source (for example quran.com), with full tashkeel. Never type an ayah from memory. For hadith, write the Arabic only when you're sure of the wording, and tell me the source (for example sunnah.com) so I can check it.
- Cross-check each hadith against the collections listed under `[hadith]` in `config.toml` using `fawazahmed0/hadith-api` (`https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/ara-<collection>.min.json`, or `pipeline/hadith.py`). In the PR body, write the collection reference, grade, and `https://sunnah.com/<collection>:<number>` link for each hadith, and clearly list any hadith you could not find or that is graded weak. Never publish a hadith you could not find without flagging it in the PR body.

## Step 3: write two files per video

Both files use the same file name and the same front matter, except `version`. Before writing, open 2-3 existing files in `content/khutbahs/` and the schema in `site/src/content.config.ts`, and copy the file naming and front matter fields exactly. If the folder is empty, name the file `<YYYY-MM-DD>-<short-slug>.md`, where the date is the video's upload date. The front matter must hold at least: video ID, current video title, YouTube URL, main ayat, surah, ayat, speaker, channel and date.

- `date`: the video's **upload date**, never today's date. Get it with `yt-dlp --skip-download --print "%(id)s %(upload_date)s" <video URL>` and turn `YYYYMMDD` into `YYYY-MM-DD` (example: `20261121` becomes `2026-11-21`). Use the same date as the file name prefix of new files. Never rename existing files.
- `channel`: the `name` of that video's `[[channels]]` block.
- `speaker`: the `speaker` of that block. Never write `Various` (or `Unknown`). If the block says `Various`, take the speaker from the video title (for example `... | Khutbah by Sh. Mohammad Elshinawy` gives `Mohammad Elshinawy`; `... | Khutbah By Ustadh Nouman Ali Khan` gives `Nouman Ali Khan`). Drop titles like Sh., Shaykh, Ustadh, Imam, Dr., the same way the existing files do. If the title names nobody, use the channel name.
- `surah` and `ayat`: the main surah and ayat. If the talk has no main surah (for example it is built on stories or hadith), write `surah: ""`, `ayat: ""` and `mainAyat: []`, keep both keys, and leave the surah out of the title. The site shows "No surah". Never guess a surah to fill them. Such a khutbah has no "The ayah" section.

### Full version: `content/khutbahs/<name>.md` (`version: "full"`)

This is the talk itself, complete, not a rewrite.

- Keep the speaker's own words, in order, from start to end. No summarizing, no trimming, no rewording, and no bullet points.
- Only these cleanups are allowed: punctuation and capital letters, fixing words the captions clearly misheard, removing filler sounds (um, uh) and caption repeats, and removing ads/promos (Step 2).
- Put every recited ayah and hadith in place, in Arabic script with full tashkeel, cross-checked as in Step 2. Write the reference after each ayah, for example: – آل عمران: 139.
- Put each ayah or hadith in its own paragraph, with a blank line before and after it, so the site shows it as a separate Arabic block. A short Arabic phrase can stay inside an English sentence.
- Group the text into paragraphs. Put a short title (`###` heading) every few paragraphs, saying what that part is about. Example: "Half the story is dangerous", "Step two: hold on to the rope together".
- Layout: front matter, `# Khutbah: <topic>`, then the titled sections. No opening dua, no closing dua, no second khutbah, and no intro or outro of your own.

### Short version: `content/short/<name>.md` (`version: "short"`)

This is the script I read out loud. Same rules as before:

- Follow the speaker's points in the same order. Write them in your own words. Don't copy the talk word for word.
- Keep the speaker's examples and stories, told simply.
- Bullet points only. One short idea per bullet, 1-2 short sentences.
- English: the simplest possible English. Short, everyday words. Easy to say out loud. No hard words, no long sentences.
- Arabic: in Arabic script with full tashkeel, the same cross-checked text as in the full version. Never change, simplify, or translate the Arabic. Quran ayat with the surah and ayah number (example: – آل عمران: 139). Hadith in Arabic.
- Keep Islamic words as they are: Allah, ﷺ, عليه السلام, رَضِيَ اللهُ عَنْهُ, iman, taqwa, Sahaba, Ansar, shuhada, munafiq, etc.
- Every 4-6 bullets, put them under a short subtitle (`###` heading) that says what that part is about.
- The first section is "### The ayah" (or "### The ayat") with the main ayat in Arabic. Skip it only when the talk has no main surah (see above).
- The last section sums up the main lesson in a few simple bullets.
- Layout: front matter, `# Khutbah: <topic>`, then the subtitled sections only. No opening dua, no closing dua, no second khutbah, and no intro or outro.

## Step 4: publish

- Create one branch for this run: `khutbah/<YYYY-MM-DD>`.
- One commit per video, holding both files. Message: `Add khutbah: <topic> (<video ID>)`.
- Push the branch and open one pull request to `main` titled `Khutbahs <YYYY-MM-DD>`. In the PR body, for each video list both file paths, the video link, the channel and its permission value, and the main ayat. Do not merge it. I will check the Arabic and merge it myself.

## Output

When done, reply with:
- The PR link and both file paths for each video.
- For each video: the channel, the topic, the main ayat, the list of subtitles (short version), and every Arabic text you added that the speaker only hinted at or that the captions didn't capture, with its source, so I can check it before Friday.
- Any part you removed as an ad, and any part you weren't sure about.
