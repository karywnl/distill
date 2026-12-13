# Distill

A short email every morning in place of the feed: at most 12 hand-picked items on the
Indian ML and startup scene, new models, datasets and tools (Radar), applied ML, careers,
and the occasional psychology read. Each item comes with a summary, plus a line on why it
matters to you or what you could build with it. Once you've read it, you're caught up.

## Setup

1. Get a free API key at [console.groq.com](https://console.groq.com).
2. Turn on 2-Step Verification for your Google account, then create an app password at
   [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. In this repo, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `GROQ_API_KEY`
   - `GMAIL_ADDRESS`
   - `GMAIL_APP_PASSWORD`
   - `DIGEST_TO` (optional): comma-separated recipients, each of whom gets their own copy
4. Open **Actions → Distill → Run workflow** to test it. After that it runs daily at 07:00 IST.

## Local run

```sh
GROQ_API_KEY=... uv run digest.py --dry-run   # writes out/digest-<date>.html
```

## Customize

All settings live in `config.py`: your profile, the sources, section sizes, the
`MIN_SCORE` quality bar, and the model. The send time is set in `.github/workflows/daily.yml`.
