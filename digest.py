"""Build and email one short, finite daily ML/AI digest.

    uv run digest.py --dry-run    # write out/digest-YYYY-MM-DD.html, send nothing
    uv run digest.py              # build and email it

Environment:
    GROQ_API_KEY        optional; without it items are picked by keywords, unsummarised
    GMAIL_ADDRESS       the Gmail account that sends the mail
    GMAIL_APP_PASSWORD  an app password for that account (not your normal password)
    DIGEST_TO           comma-separated recipients, each gets their own copy
                        (defaults to GMAIL_ADDRESS)
"""
from __future__ import annotations

import argparse
import calendar
import html
import json
import os
import re
import smtplib
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import feedparser

import config
import radar

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state" / "sent.json"
OUT_DIR = ROOT / "out"
IST = timezone(timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (compatible; daily-digest/1.0)"
SECTION_KEYS = [s[0] for s in config.SECTIONS]


# ---------------------------------------------------------------- fetching

def clean(text: str, limit: int) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text[:limit].rsplit(" ", 1)[0] + "…" if len(text) > limit else text


def fetch_source(source):
    name, url, hint, cap = source
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
    except Exception as exc:  # one dead feed must never stop the digest
        return name, [], f"{type(exc).__name__}"
    feed = feedparser.parse(data)
    cutoff = time.time() - config.LOOKBACK_HOURS * 3600
    items = []
    for e in feed.entries:
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        if stamp and calendar.timegm(stamp) < cutoff:
            continue
        link = e.get("link")
        title = clean(e.get("title", ""), 200)
        if not link or not title:
            continue
        body = e.get("summary", "")
        if e.get("content"):
            body = e["content"][0].get("value", body)
        items.append({
            "source": name, "hint": hint, "link": link, "title": title,
            "text": clean(body, 1200), "dated": bool(stamp),
        })
    # Undated entries are a guess; keep only the newest few of them.
    dated = [i for i in items if i["dated"]]
    items = dated if dated else items[:3]
    return name, items[:cap], None


def gather():
    with ThreadPoolExecutor(max_workers=8) as pool:
        radar_job = pool.submit(radar.gather)
        results = list(pool.map(fetch_source, config.SOURCES + radar.release_sources()))
        radar_items, failed = radar_job.result()
    items = list(radar_items)
    for name, got, err in results:
        if err:
            failed.append(name)
        items.extend(i for i in got if not radar.is_patch_release(i))
    return items, failed


def load_sent() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_sent(sent: dict, chosen: list):
    today = datetime.now(IST).date()
    for it in chosen:
        sent[it["link"]] = today.isoformat()
    keep_after = (today - timedelta(days=21)).isoformat()
    sent = {k: v for k, v in sent.items() if v >= keep_after}
    STATE_FILE.parent.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(sent, indent=0, sort_keys=True))


# ---------------------------------------------------------------- Groq

def groq(messages, max_tokens: int) -> dict:
    model = os.environ.get("GROQ_MODEL") or config.GROQ_MODEL
    payload = {
        "model": model, "messages": messages, "temperature": 0.2,
        "max_tokens": max_tokens, "response_format": {"type": "json_object"},
    }
    if "gpt-oss" in model:
        # Reasoning tokens count against max_tokens; keep thinking short and hidden.
        payload.update(reasoning_effort="low", include_reasoning=False, max_tokens=max_tokens + 3000)
    body = json.dumps(payload).encode()
    for attempt in range(5):
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions", data=body,
            headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
                     "Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                content = json.load(resp)["choices"][0]["message"]["content"]
            return json.loads(content)
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:  # rate limit: wait as told
                wait = float(exc.headers.get("retry-after") or 20 * (attempt + 1))
                time.sleep(min(wait, 90))
                continue
            detail = exc.read()[:400].decode("utf-8", "replace")
            if "decommissioned" in detail or "model_not_found" in detail or exc.code == 404:
                raise RuntimeError(f"Groq model '{model}' is gone. Pick a current one from "
                                   "console.groq.com/docs/models and set GROQ_MODEL in "
                                   f"config.py. Groq said: {detail}")
            raise RuntimeError(f"Groq HTTP {exc.code}: {detail}")
        except ValueError:  # model returned broken JSON; ask again
            continue
    raise RuntimeError("Groq: gave up after retries")


SECTION_GUIDE = "\n".join(f'- "{k}": {label} (at most {n})' for k, label, n in config.SECTIONS)


def build_listing(candidates: list) -> str:
    # Shrink snippets, then drop the oldest-listed extras, until it fits the budget.
    for snippet in (120, 60, 0):
        listing = "\n".join(
            f'{i}. [{c["source"]}] {c["title"]}' + (f' :: {clean(c["text"], snippet)}' if snippet else "")
            for i, c in enumerate(candidates))
        if len(listing) <= config.MAX_PROMPT_CHARS:
            return listing
    return listing[:config.MAX_PROMPT_CHARS].rsplit("\n", 1)[0]


def pick_with_llm(candidates: list) -> list:
    listing = build_listing(candidates)
    picked = groq([
        {"role": "system", "content":
            "You are a strict editor building a short daily briefing for one reader.\n"
            f"Reader profile:\n{config.PROFILE}\n"
            f"Sections:\n{SECTION_GUIDE}\n"
            "Never pick filler: a section may stay empty. "
            "Skip duplicates of the same story (keep the best source), press-release puff, "
            "listicles and clickbait. Section rules: 'career' only for pieces about jobs, "
            "hiring, skills employers want, interviews, or choosing a path; 'applied' only "
            "for things a newcomer could learn or use (not niche tool changelogs); 'paper' "
            "only for a paper a classical-ML student could follow; 'radar' for new models, "
            "datasets, repos and tool releases the reader could actually try or build with "
            "(skip image/video generation, hype demos and minor updates); 'mind' only if it is a "
            "genuinely good psychology read. "
            "Return your best 15 candidates (fewer only if there are fewer), each with a score: "
            "5 = the reader would be worse off missing it, 4 = clearly useful to them, "
            "3 = decent but optional, 1-2 = not for them. Score honestly; the script applies "
            "the cut-off, so do not leave out items just because they score low. "
            'Reply as JSON: {"picks": [{"id": <number>, "section": "<key>", "score": <1-5>}]} '
            "ordered from most to least important."},
        {"role": "user", "content": listing},
    ], max_tokens=1000)
    scored = []
    for p in picked.get("picks", []):
        try:
            item, score = candidates[int(p["id"])], int(p.get("score", 0))
        except (KeyError, ValueError, IndexError, TypeError):
            continue
        sec = p.get("section") if p.get("section") in SECTION_KEYS else item["hint"]
        scored.append((score, sec, item))
        print(f"  score {score}  [{sec}] {item['title'][:70]}")

    limits = {k: n for k, _, n in config.SECTIONS}
    chosen, used, per_section = [], set(), {k: 0 for k in SECTION_KEYS}

    def take(min_score, limit):
        for score, sec, item in scored:
            if len(chosen) >= limit:
                return
            if score < min_score or item["link"] in used or per_section[sec] >= limits[sec]:
                continue
            used.add(item["link"])
            per_section[sec] += 1
            chosen.append({**item, "section": sec})

    take(config.MIN_SCORE, config.MAX_ITEMS)
    take(3, config.MIN_ITEMS)  # slow day: top up with the best score-3 items
    return chosen


def summarise_with_llm(chosen: list) -> dict:
    listing = "\n\n".join(
        f'id {i}\nSection: {c["section"]}\nTitle: {c["title"]}\nSource: {c["source"]}\nText: {c["text"]}'
        for i, c in enumerate(chosen))
    out = groq([
        {"role": "system", "content":
            f"Reader profile:\n{config.PROFILE}\n"
            "For each item write:\n"
            '- "summary": 2-3 plain sentences on what actually happened or what the piece '
            "argues. Concrete facts (numbers, names) over adjectives. No hype words.\n"
            '- "why": one short sentence on why it matters to THIS reader (their skills, '
            "job search in India, or choice of path). If it barely matters, say so honestly.\n"
            'For items in section "radar", "summary" says in plain words what the model, '
            'dataset, repo or release is and what is new about it, and "why" is instead one '
            "concrete project idea the reader could build with it, sized for a student "
            "learning PyTorch and FastAPI.\n"
            'Also write "takeaway": one calm sentence tying today\'s items together, or a '
            "useful observation for the reader's career. No motivational fluff.\n"
            'Reply as JSON: {"items": [{"id": <number>, "summary": "...", "why": "..."}], '
            '"takeaway": "..."}'},
        {"role": "user", "content": listing},
    ], max_tokens=2500)
    for entry in out.get("items", []):
        try:
            chosen[int(entry["id"])].update(summary=entry.get("summary", ""), why=entry.get("why", ""))
        except (KeyError, ValueError, IndexError, TypeError):
            pass
    return out


# ---------------------------------------------------------------- no-key fallback

KEYWORDS = {
    "india": 3, "indian": 3, "bengaluru": 2, "bangalore": 2, "indiaai": 3,
    "machine learning": 3, "ml": 2, "ai": 2, "genai": 2, "llm": 2, "data science": 3,
    "hiring": 2, "jobs": 2, "internship": 3, "salary": 2, "skills": 1, "startup": 1,
    "python": 1, "model": 1, "open source": 1, "psychology": 1,
}


def pick_with_keywords(candidates: list) -> list:
    def score(c):
        text = f'{c["title"]} {c["text"]}'.lower()
        return sum(w for k, w in KEYWORDS.items() if re.search(rf"\b{re.escape(k)}\b", text))
    limits = {k: n for k, _, n in config.SECTIONS}
    chosen, per_section = [], {k: 0 for k in SECTION_KEYS}
    for c in sorted(candidates, key=score, reverse=True):
        if score(c) < 3 or per_section[c["hint"]] >= limits[c["hint"]]:
            continue
        per_section[c["hint"]] += 1
        chosen.append({**c, "section": c["hint"], "summary": clean(c["text"], 300), "why": ""})
        if len(chosen) >= config.MAX_ITEMS:
            break
    return chosen


# ---------------------------------------------------------------- email

def render(chosen: list, takeaway: str, failed: list, total_seen: int) -> str:
    e = html.escape
    day = datetime.now(IST).strftime("%A, %d %B %Y")
    parts = [
        '<div style="max-width:620px;margin:0 auto;padding:24px 16px;'
        'font-family:Georgia,serif;color:#222;line-height:1.55;font-size:16px">',
        f'<div style="font-family:Helvetica,Arial,sans-serif;font-size:13px;color:#777">{e(day)}</div>',
        '<h1 style="font-size:24px;margin:4px 0 16px">Your daily briefing</h1>',
    ]
    if takeaway:
        parts.append(f'<p style="background:#f5f3ee;padding:12px 14px;border-radius:6px;'
                     f'margin:0 0 8px">{e(takeaway)}</p>')
    for key, label, _ in config.SECTIONS:
        items = [c for c in chosen if c["section"] == key]
        if not items:
            continue
        parts.append(f'<h2 style="font-family:Helvetica,Arial,sans-serif;font-size:13px;'
                     f'letter-spacing:.08em;text-transform:uppercase;color:#8a5a2b;'
                     f'margin:28px 0 8px;border-bottom:1px solid #e6e1d8;padding-bottom:4px">'
                     f'{e(label)}</h2>')
        for c in items:
            parts.append(
                f'<div style="margin:0 0 18px">'
                f'<a href="{e(c["link"])}" style="color:#1a1a1a;font-size:18px;font-weight:bold;'
                f'text-decoration:none">{e(c["title"])}</a>'
                f'<div style="font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#888;'
                f'margin:2px 0 4px">{e(c["source"])}</div>'
                f'<div>{e(c.get("summary", ""))}</div>')
            if c.get("why"):
                parts.append(f'<div style="color:#555;font-style:italic;margin-top:4px">'
                             f'{"You could build" if c["section"] == "radar" else "Why it matters to you"}: '
                             f'{e(c["why"])}</div>')
            parts.append("</div>")
    if not chosen:
        parts.append("<p>Nothing worth your time today. Enjoy the quiet.</p>")
    footer = (f"That's everything. {total_seen} new posts were checked so you don't have to; "
              f"these {len(chosen)} were the ones worth it. You're caught up.")
    parts.append(f'<p style="margin-top:32px;padding-top:12px;border-top:1px solid #e6e1d8;'
                 f'font-family:Helvetica,Arial,sans-serif;font-size:13px;color:#777">{e(footer)}')
    if failed:
        parts.append(f'<br>Couldn\'t reach today: {e(", ".join(failed))}.')
    parts.append("</p></div>")
    return "\n".join(parts)


def recipients() -> list:
    raw = os.environ.get("DIGEST_TO") or os.environ.get("GMAIL_ADDRESS", "")
    return [a.strip() for a in re.split(r"[,\s]+", raw) if a.strip()]


def send_gmail(html_body: str, subject: str, to: str):
    sender = os.environ["GMAIL_ADDRESS"]
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Daily Briefing <{sender}>", to
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(sender, os.environ["GMAIL_APP_PASSWORD"])
        smtp.sendmail(sender, [to], msg.as_string())


def send(html_body: str, subject: str):
    """One separate email per recipient, so nobody sees anyone else's address."""
    to_list = recipients()
    if not to_list:
        raise SystemExit("No recipients: set DIGEST_TO (comma-separated addresses)")
    failures = []
    for to in to_list:
        try:
            send_gmail(html_body, subject, to)
        except Exception as exc:  # one bad address shouldn't stop the rest
            failures.append(to)
            print(f"failed to send to one recipient: {exc}")
    print(f"sent to {len(to_list) - len(failures)} of {len(to_list)} recipients")
    if len(failures) == len(to_list):
        raise SystemExit("every send failed")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="write HTML to out/, don't send")
    args = ap.parse_args()

    candidates, failed = gather()
    sent = load_sent()
    candidates = [c for c in candidates if c["link"] not in sent]
    print(f"{len(candidates)} new candidates; unreachable: {failed or 'none'}")

    takeaway = ""
    if os.environ.get("GROQ_API_KEY"):
        chosen = pick_with_llm(candidates) if candidates else []
        if chosen:
            takeaway = summarise_with_llm(chosen).get("takeaway", "")
    else:
        print("GROQ_API_KEY not set: using keyword ranking, no summaries")
        chosen = pick_with_keywords(candidates)

    body = render(chosen, takeaway, failed, len(candidates))
    subject = f"Daily briefing · {datetime.now(IST).strftime('%a %d %b')} · {len(chosen)} items"
    if args.dry_run:
        OUT_DIR.mkdir(exist_ok=True)
        path = OUT_DIR / f"digest-{datetime.now(IST).date()}.html"
        path.write_text(body, encoding="utf-8")
        print(f"wrote {path}")
        return
    send(body, subject)
    save_sent(sent, chosen)
    print(f"sent {len(chosen)} items")


if __name__ == "__main__":
    sys.exit(main())
