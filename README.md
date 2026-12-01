# Last-Minute Imam

Ready-to-read Jumu'ah khutbah scripts, drafted automatically from recent YouTube khutbahs.

Every two weeks on Wednesday night (configurable via `every_n_weeks` in `config.toml`), a GitHub Action finds new khutbahs on the channels you allowed. Gemini drafts full and ~10-minute scripts in simple English. [pipeline/quran.py](pipeline/quran.py) fills in and cross-checks every Quran quote against Quran.com (verifying ayah numbers, fixing minor spelling slips or wrong references, and checking any directly typed Arabic). A draft pull request lands for you to review — when you merge it, the site, PDFs, and newsletter drafts go out.

```mermaid
flowchart LR
  A["Wed cron (every 2 weeks)"] --> B["YouTube Data API"]
  B --> C["Gemini API (YouTube URL)"]
  C --> D["Quran.com API fills & cross-checks ayat"]
  D --> E["Draft PR: you review fixes & Arabic"]
  E -->|merge| F["Astro build + PDFs"]
  F --> G["Cloudflare Pages + R2"]
  F --> H["Buttondown drafts"]
  I["Lemon Squeezy webhook"] --> J["Pages Function tags supporters"]
```

## Before you launch

1. **Permission.** Get permission from every channel you want to use. When a channel says yes, set `permission = "GRANTED <date> ..."` in [config.toml](config.toml). The pipeline skips every channel that isn't `GRANTED`.
2. **Delete the sample.** `content/khutbahs/2026-11-20-sample-script.md` is a draft that only shows in dev.

## Repo layout

```text
config.toml            channels, cadence (every_n_weeks), model, title filter, Quran script
pipeline/              Python: weekly run, Gemini draft, Quran fill, lint, PDFs, newsletter
  prompt/              style rules + fixed opening, closing, second khutbah (edit these freely)
content/khutbahs/      full scripts (markdown, written by the pipeline, edited by you)
content/short/         ~10-minute versions, same file names
data/done.json         video IDs already drafted
site/                  Astro website + Cloudflare Pages Functions (webhook, signed PDFs)
tests/                 stdlib unittest, no installs needed
.github/workflows/     weekly.yml (drafts), deploy.yml (publish), ci.yml (tests + build)
```

## One-time setup (about an hour)

### 1. Accounts and keys

| Service | What to do | Cost |
|---|---|---|
| Google Cloud (personal) | Create a project, enable **YouTube Data API v3**, create an API key, restrict it to that API | Free |
| Google AI Studio | Create a **Gemini API key**, turn on billing, set a budget alert (for example €10/month) | ~€0.50-3/month |
| Cloudflare | Add your domain. Create the Pages project with `npx wrangler pages project create last-minute-imam` and the bucket with `npx wrangler r2 bucket create last-minute-imam-pdfs`. Create an API token with "Cloudflare Pages: Edit" and "Workers R2 Storage: Edit" | Free + domain |
| Buttondown | Create the newsletter and copy the API key. Put your username in `site/site.config.mjs` | Free under 100 subscribers, paid after |
| Lemon Squeezy (later) | Create the products (Supporter monthly/yearly, Masjid, Donation). Add a webhook to `https://<domain>/api/lemonsqueezy` (events listed in `site/functions/api/lemonsqueezy.ts`). Paste the checkout links into `site/site.config.mjs` | 5% + 50¢ per sale |

Generate a random signing secret once, for example with `openssl rand -hex 32`.

### 2. GitHub repo settings

Settings > Secrets and variables > Actions:

| Secret | Used by |
|---|---|
| `YOUTUBE_API_KEY` | weekly |
| `GEMINI_API_KEY` | weekly |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | deploy |
| `BUTTONDOWN_API_KEY` | deploy (newsletter drafts) |
| `PDF_SIGNING_SECRET` | deploy (signed PDF links) |

Variables (optional): `CF_PAGES_PROJECT` (default `last-minute-imam`), `R2_BUCKET` (default `last-minute-imam-pdfs`).

Also turn on Settings > Actions > General > **"Allow GitHub Actions to create and approve pull requests"**. Without it the weekly job can't open its PR.

### 3. Cloudflare Pages secrets

Either in the dashboard (Pages > last-minute-imam > Settings > Variables and Secrets) or from `site/`:

```bash
npx wrangler pages secret put PDF_SIGNING_SECRET --project-name last-minute-imam
npx wrangler pages secret put LEMONSQUEEZY_WEBHOOK_SECRET --project-name last-minute-imam
npx wrangler pages secret put BUTTONDOWN_API_KEY --project-name last-minute-imam
```

Check that the R2 binding `PDFS` (from `site/wrangler.toml`) shows up under Settings > Bindings.

## Publishing flow

1. **Wednesday 22:00 UTC, every two weeks**: `weekly.yml` fires every Wednesday, but with `every_n_weeks = 2` in `config.toml` scheduled runs only work on even ISO weeks. Set it to `1` for every week. If something is new, you get a draft PR named "Khutbah drafts: ...".
2. **You review**: the PR description lists hinted Arabic, hadith to verify, Quran references and spelling it fixed, Arabic it couldn't match, and style warnings. Edit the markdown right in the PR if you need to.
3. **Merge**: `deploy.yml` builds the PDFs, uploads them to R2, deploys the site, and creates two Buttondown drafts: public, and supporters with signed PDF links.
4. **Thursday**: in Buttondown, send the public draft to everyone and the supporters draft to the `supporter` + `masjid` tags.

Run it manually any time (ignores `every_n_weeks`):

- **GitHub Actions UI**: Actions > **Weekly khutbah drafts** > **Run workflow** (optionally enter a YouTube `video_id`).
- **Locally**: `python -m pipeline.run_weekly` (add `--dry-run`, `--video-id <ID>`, or `--allow-pending` for testing).

If one video fails (private, too long, quota), the others still get drafted and the failed one is retried on the next run. The job only fails, and GitHub emails you, when nothing could be drafted.

If you close a PR without merging, its video IDs aren't saved in `data/done.json`, so they come back on the next run. To skip a video for good, add its ID to `data/done.json` by hand.

## Local development

```bash
# Pipeline tests: no installs needed
python3 -m unittest discover -s tests -t .

# Pipeline for real (needs keys)
python3 -m venv .venv && . .venv/bin/activate
pip install -r pipeline/requirements.txt
export YOUTUBE_API_KEY=... GEMINI_API_KEY=...
python -m pipeline.run_weekly --dry-run --allow-pending        # list only
python -m pipeline.run_weekly --video-id bNhh8kJljL8 --allow-pending   # private test draft
python -m pipeline.make_pdfs --out build/pdf                   # needs Amiri + Noto fonts

# Website
cd site && npm install && npm run dev                          # http://localhost:4321
```

If YouTube URL input ever fails for a video, pass your own transcript: `--transcript talk.txt`.

## How the Quran text stays correct

The prompt forbids the model from typing ayat. It writes `{{quran:2:204-208~وَمِنَ النَّاسِ مَن}}` for full ayat (the words after `~` are the start of the first ayah) or `{{quran:2:204|وَهُوَ أَلَدُّ الْخِصَامِ}}` for a phrase. [pipeline/quran.py](pipeline/quran.py) then:

- checks the surah and ayah numbers against the 114-surah table (6236 ayat),
- pulls the exact text from the Quran.com API (`imlaei` or `uthmani`, set in `config.toml`) and adds `– البقرة: 204-208`,
- for full ayat, checks the first ayah really starts with the words after `~`. If the number is off, it moves the range to the right ayah,
- for phrases, finds the phrase inside the real ayah, ignoring harakat, and swaps in the verified spelling. Small slips (a missing letter or hamza) are matched word by word. If the phrase is in another ayah, it searches the nearby ayat, the whole surah and the other surahs of the talk, and fixes the reference,
- Arabic the model typed directly, outside a placeholder, is searched the same way and swapped for the verified text. Honorifics like صلى الله عليه وسلم and runs under 3 words are left alone.

Every fix is listed in the PR, so you can see what changed. Anything it still can't match keeps the model's text and is flagged.

Hadith can't be checked automatically. They're marked and listed in the PR for you to verify on sunnah.com.

## Monthly cost at launch

| Item | Cost |
|---|---|
| Domain | ~€1 |
| Cloudflare Pages, Functions, R2 (under 10 GB) | €0 |
| GitHub Actions | €0 |
| YouTube Data API | €0 |
| Gemini API (4-12 scripts) | ~€0.50-3 |
| Buttondown | €0 at first, then about €9-15 |
| Lemon Squeezy | 5% + 50¢ per payment |

## Things to check on first run

These I couldn't test from where I wrote the code:

- [ ] `model` in `config.toml`: use the current best Gemini model name.
- [ ] Gemini YouTube URL input works with your key (it's a documented API feature, but limits change).
- [ ] Quran.com API v4 still returns `text_imlaei` / `text_uthmani` from `/quran/verses/{script}?chapter_number=N`. The pipeline fails loudly if the ayah count is wrong.
- [ ] Buttondown API field names (`email_address`, `tags`, `status: "draft"`) still match their docs.
- [ ] `npm install && npm run build` in `site/` passes (CI does this on every PR).
