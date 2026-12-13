"""Radar: what's new and trending that you could build with.

Pulls trending models, datasets and apps from Hugging Face, fast-rising new GitHub repos,
and feature releases of key tools. Returns candidates in the same shape as the feeds in distill.py.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UA = "Mozilla/5.0 (compatible; distill/1.0)"

# Hugging Face pipeline tags worth showing; everything else (image/video generation,
# detection, ...) is out of scope for this reader.
HF_MODEL_TASKS = {
    "text-generation", "automatic-speech-recognition", "text-to-speech", "text-to-audio",
    "audio-to-audio", "audio-text-to-text", "audio-classification", "voice-activity-detection",
    "feature-extraction", "sentence-similarity", "text-classification", "token-classification",
    "translation", "summarization", "question-answering", "image-text-to-text", "any-to-any",
    "text-ranking", "zero-shot-classification",
}
NOISE = re.compile(r"gguf|awq|gptq|exl2|mlx|fp8|int4|int8|bnb|quant|abliterated|uncensored|nsfw", re.I)

# (owner/repo, label) for tools whose feature releases are worth knowing about.
RELEASE_REPOS = [
    ("huggingface/transformers", "Transformers"),
    ("pytorch/pytorch", "PyTorch"),
    ("ollama/ollama", "Ollama"),
    ("vllm-project/vllm", "vLLM"),
    ("scikit-learn/scikit-learn", "scikit-learn"),
    ("unslothai/unsloth", "Unsloth"),
    ("fastapi/fastapi", "FastAPI"),
]

# GitHub topics for "new repos gaining stars fast", with a star threshold each.
GITHUB_TOPICS = [("llm", 150), ("machine-learning", 100), ("speech-recognition", 30),
                 ("text-to-speech", 30), ("rag", 50)]


def _get(url: str, headers: dict | None = None, raw: bool = False):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    return data if raw else json.loads(data)


def _readme(repo_id: str, kind: str) -> str:
    """First part of a Hugging Face model/dataset/space card, without front matter."""
    prefix = {"model": "", "dataset": "datasets/", "space": "spaces/"}[kind]
    try:
        text = _get(f"https://huggingface.co/{prefix}{repo_id}/raw/main/README.md", raw=True)
    except Exception:
        return ""
    text = text.decode("utf-8", "replace")
    text = re.sub(r"\A---.*?---", "", text, flags=re.S)       # YAML front matter
    text = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)", " ", text)  # html, images
    return re.sub(r"\s+", " ", text).strip()[:1200]


def hf_trending():
    items = []
    models = _get("https://huggingface.co/api/models?sort=trendingScore&limit=40")
    for m in models:
        if m.get("pipeline_tag") not in HF_MODEL_TASKS or NOISE.search(" ".join([m["id"], *m.get("tags", [])])):
            continue
        items.append(("model", m["id"], f'{m["pipeline_tag"]}, {m.get("likes", 0)} likes'))
    datasets = _get("https://huggingface.co/api/datasets?sort=trendingScore&limit=15")
    items += [("dataset", d["id"], f'dataset, {d.get("likes", 0)} likes') for d in datasets
              if not NOISE.search(d["id"])]
    spaces = _get("https://huggingface.co/api/spaces?sort=trendingScore&limit=15")
    items += [("space", s["id"], f'demo app, {s.get("likes", 0)} likes') for s in spaces
              if s.get("likes", 0) >= 100 and not NOISE.search(s["id"])]
    caps = {"model": 12, "dataset": 6, "space": 5}
    kept, seen = [], {}
    for kind, rid, meta in items:
        seen[kind] = seen.get(kind, 0) + 1
        if seen[kind] <= caps[kind]:
            kept.append((kind, rid, meta))
    with ThreadPoolExecutor(max_workers=8) as pool:
        cards = list(pool.map(lambda k: _readme(k[1], k[0]), kept))
    prefix = {"model": "", "dataset": "datasets/", "space": "spaces/"}
    return [{
        "source": "Hugging Face trending", "hint": "radar",
        "link": f"https://huggingface.co/{prefix[kind]}{rid}",
        "title": f"{rid} ({meta})", "text": card or meta, "dated": True,
    } for (kind, rid, meta), card in zip(kept, cards)]


SPAMMY = re.compile(r"uncensored|jailbreak|crypto|signals|airdrop|crack|free-", re.I)


def _trusted_owner(login: str, headers: dict) -> bool:
    """New GitHub repos with bought stars, often carrying malware, come from fresh or
    empty accounts. Keep orgs and people with an account over a year old and a following."""
    try:
        u = _get(f"https://api.github.com/users/{login}", headers)
    except Exception:
        return False
    age_days = (datetime.now(timezone.utc) - datetime.fromisoformat(u["created_at"].replace("Z", "+00:00"))).days
    return age_days > 365 and (u.get("type") == "Organization" or u.get("followers", 0) >= 25)


def github_rising():
    since = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d")
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    items, seen = [], set()
    for topic, stars in GITHUB_TOPICS:
        q = f"topic:{topic}+created:>{since}+stars:>{stars}"
        res = _get(f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=5", headers)
        for r in res.get("items", []):
            if r["full_name"] in seen or SPAMMY.search(f'{r["full_name"]} {r.get("description") or ""}'):
                continue
            seen.add(r["full_name"])
            if not _trusted_owner(r["owner"]["login"], headers):
                continue
            items.append({
                "source": "GitHub new & rising", "hint": "radar", "link": r["html_url"],
                "title": f'{r["full_name"]} ({r["stargazers_count"]} stars in under 10 days)',
                "text": f'{r.get("description") or ""} Topics: {", ".join(r.get("topics", [])[:8])}. '
                        f'Language: {r.get("language")}.', "dated": True,
            })
    return items


def release_sources():
    """Release feeds, in the (name, url, hint, cap) shape config.SOURCES uses."""
    return [(f"{label} releases", f"https://github.com/{repo}/releases.atom", "radar", 2)
            for repo, label in RELEASE_REPOS]


PATCH = re.compile(r"\b(patch|hotfix|alpha|beta|nightly|preview)\b|\d(rc|a|b|dev)\d*\b"
                   r"|v?\d+\.\d+\.[1-9]\d*\b", re.I)


def is_patch_release(item: dict) -> bool:
    if not item["source"].endswith(" releases"):
        return False
    # Real releases carry a version number; skip tags like "viable/strict/…" and patches.
    return not re.search(r"\d+\.\d+", item["title"]) or bool(PATCH.search(item["title"]))


def gather():
    """Returns (items, failed source names). Release feeds are fetched by distill.py."""
    items, failed = [], []
    for name, fn in (("Hugging Face trending", hf_trending), ("GitHub new & rising", github_rising)):
        try:
            items += fn()
        except Exception as exc:
            print(f"radar source failed: {name}: {type(exc).__name__}")
            failed.append(name)
    return items, failed
