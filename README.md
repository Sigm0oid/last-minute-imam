# Last-Minute Imam

Ready-to-read Jumu'ah khutbah scripts in simple English, written in Markdown and published as a fast static website.

## Overview

Many khateebs are asked to deliver a Friday khutbah on short notice. **Last-Minute Imam** turns recent khutbahs from trusted speakers into clear, bullet-point Markdown scripts that are easy to read aloud on the minbar—with verified Arabic Quranic text, simple everyday English, and a clean web layout that prints directly from the browser.

## How It Works

```mermaid
flowchart LR
  A["New Khutbah Video"] --> B["Draft Markdown Script"]
  B --> C["Verify Quran Text (Quran.com)"]
  C --> D["Pull Request & Human Review"]
  D -->|Merge to main| E["Build & Deploy Astro Site"]
```

1. **Discover & Draft** — New khutbahs from approved channels are turned into structured Markdown scripts (full and optional ~10-minute short versions) following the speaker's points in plain English.
2. **Verify Quranic Arabic** — Every Quran reference is pulled from and cross-checked against the [Quran.com](https://quran.com) API to prevent typos or mismatched ayah numbers; any hadith or unverified Arabic is flagged for manual review.
3. **Human Review** — New scripts arrive as a pull request so a human reads every line and checks the Arabic before publishing.
4. **Publish** — Merging to `main` builds the static Astro site from `content/` and deploys it to Cloudflare Pages, with optional Buttondown newsletter drafts.

## Repository Structure

```text
content/
  khutbahs/        Published full-length khutbah scripts (Markdown)
  short/           Optional ~10-minute short versions (Markdown)
data/
  done.json        Index of processed YouTube video IDs
pipeline/          Python scripts for discovery, drafting, Quran verification, linting, and newsletters
  prompt/          Style guidelines and reusable khutbah sections
site/              Astro static website and Cloudflare Pages Functions
tests/             Unit tests for the pipeline and Quran verifier
.github/workflows/ CI tests/build, scheduled drafting, and Cloudflare Pages deployment
```

## Content Format

Each khutbah is a standalone Markdown file in `content/khutbahs/` with YAML front matter (title, topic, main ayat, speaker, source video link, date, and tags) followed by subtitled bullet-point sections. The Astro site renders these Markdown files directly with automatic RTL direction and Arabic typography (`Amiri`) alongside clean Latin typography (`Noto Sans`).

## Editorial Policy

- All ideas belong to the original speakers; every published script links prominently back to the source video.
- Quranic verses are never simplified or altered and are cross-checked against Quran.com.
- Every script is reviewed by a human before merge, and readers are encouraged to review the Arabic once before delivering it.

## Biweekly GitHub Automation Setup

`.github/workflows/weekly.yml` runs every two weeks (Wednesdays at 20:37 UTC on even ISO weeks, controlled by `every_n_weeks = 2` in `config.toml`) and opens a **draft pull request** with new full and short khutbah scripts plus Quran/hadith verification checklists.

To enable it on GitHub:

1. **Add `GEMINI_API_KEY`** under **Settings → Secrets and variables → Actions → New repository secret** (from [Google AI Studio](https://aistudio.google.com/apikey)).
2. **Optional — `YOUTUBE_API_KEY`**: If omitted, the pipeline automatically discovers videos via `yt-dlp` and falls back to YouTube's public RSS feed. Adding a YouTube Data API v3 key makes scanning large lookbacks faster and avoids YouTube rate limits.
3. **Allow Actions to open PRs**: Under **Settings → Actions → General → Workflow permissions**, enable **Allow GitHub Actions to create and approve pull requests**.
4. **Test manually**: Open **Actions → Biweekly khutbah drafts → Run workflow**. Use `dry_run: true` first to verify channel scanning without calling Gemini or opening a PR.

## License

This project is licensed under the terms in [LICENSE](LICENSE).
