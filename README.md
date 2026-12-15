<p align="center"><img src="assets/icon.svg" width="96" alt="Distill icon"></p>

<h1 align="center">Distill</h1>

<p align="center">The ML internet, distilled into one calm daily email.</p>

Distill replaces the feed with one short email each day. It has at most 12 hand-picked
items: the Indian ML and startup scene, new models, datasets and tools (Radar), applied ML,
careers, and the occasional psychology read. Each item comes with a summary, plus a line on
why it matters to you or what you could build with it. Once you've read it, you're caught up.

## Setup

1. Get a free API key at [console.groq.com](https://console.groq.com).
2. Turn on 2-Step Verification for your Google account, then create an app password at
   [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. In this repo, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `GROQ_API_KEY`
   - `GMAIL_ADDRESS`
   - `GMAIL_APP_PASSWORD`
   - `DISTILL_TO` (optional): comma-separated recipients, each of whom gets their own copy.
     Without it, only `GMAIL_ADDRESS` gets the email.
4. Open **Actions → Distill → Run workflow** to test it. After that it runs once a day. The schedule asks for 07:00 IST, but GitHub often
   starts scheduled runs hours late, so the email can arrive any time that day.

## Local run

```sh
GROQ_API_KEY=... uv run distill.py --dry-run   # writes out/distill-<date>.html
```

## Customize

All settings live in `config.py`: your profile, the sources, section sizes, the
`MIN_SCORE` quality bar, and the model. The send time is set in `.github/workflows/daily.yml`.

## License

[MIT](LICENSE)
