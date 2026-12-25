"""News layer: fetch Pakistani market headlines and (optionally) score their
overall sentiment with an LLM.

Headlines come from Business Recorder; we read them from the article URL slugs,
which is far more robust than scraping the page's HTML structure. We deliberately
do NOT keyword-match headlines to individual companies — many PSX names are common
English words (Unity, Security, Digital), so keyword matching is too error-prone
to drive investment decisions. Precise per-company news is left to the LLM layer.

Sentiment scoring runs ONLY if an LLM API key is configured (LLM_API_KEY, with
LLM_MODEL/LLM_API_URL optional). Without a key we still show the headlines — the
news is informational and never silently fabricated.
"""
from __future__ import annotations

import os
import re
import json
import html as _html

from .http import make_session, get

# Pakistan-focused sources only (the global /markets feed is too noisy to tag to
# specific PSX companies).
SOURCES = [
    "https://www.brecorder.com/business-finance",
    "https://www.brecorder.com/pakistan",
]
_NEWS_RE = re.compile(r'brecorder\.com/news/(\d+)/([a-z0-9-]+)')


def _slug_to_title(slug: str) -> str:
    words = slug.replace("-", " ").split()
    return " ".join(words).capitalize()


# Keywords that mark a headline as locally relevant to a PSX investor.
_LOCAL = ("pakistan", "psx", "kse", "sbp", "rupee", "pkr", "karachi", "lahore",
          "islamabad", "budget", "imf", "fbr", "exports", "imports", "inflation",
          "policy-rate", "interest-rate", "tax", "dividend", "profit", "earnings",
          "cement", "bank", "oil", "gas", "fertilizer", "energy", "power", "ogdc",
          "ppl", "textile", "tariff", "economy", "t-bill", "bond", "sukuk", "cpi")


# Foreign-market terms: drop the headline unless it also mentions Pakistan.
_FOREIGN = ("iron-ore", "copper", "shanghai", "nikkei", "yuan", "thai", "tokyo",
            "wall-street", "nasdaq", "dow-jones", "brent", "india", "china",
            "chinas", "japan", "japans", "asian-markets", "us-stocks", "europe")


def pakistan_relevant(headlines: list[dict]) -> list[dict]:
    """Keep headlines relevant to Pakistan's economy/markets; drop foreign ones."""
    out = []
    for h in headlines:
        slug = h["slug"]
        words = set(slug.split("-"))
        local = any(k in words or k in slug for k in _LOCAL)
        foreign = any(k in slug for k in _FOREIGN) and "pakistan" not in slug
        if local and not foreign:
            out.append(h)
    return out


def fetch_headlines(session=None, limit: int = 40) -> list[dict]:
    """Return [{id, title, url, slug}] of recent headlines, newest first-ish."""
    session = session or make_session()
    seen: set[str] = set()
    out: list[dict] = []
    for src in SOURCES:
        try:
            resp = get(session, src, retries=2)
        except Exception:
            continue
        for art_id, slug in _NEWS_RE.findall(resp.text):
            if art_id in seen:
                continue
            seen.add(art_id)
            out.append({
                "id": art_id, "slug": slug,
                "title": _slug_to_title(slug),
                "url": f"https://www.brecorder.com/news/{art_id}/{slug}",
            })
    # Business Recorder ids increase over time → higher id ≈ more recent
    out.sort(key=lambda h: int(h["id"]), reverse=True)
    return out[:limit]


def score_sentiment(headlines: list[dict]) -> dict:
    """Optional: score each headline -1..+1 via an LLM. Empty if no key set."""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key or not headlines:
        return {}
    model = os.environ.get("LLM_MODEL", "claude-haiku-5-5")
    url = os.environ.get("LLM_API_URL", "https://api.anthropic.com/v1/messages")
    titles = [h["title"] for h in headlines[:25]]
    prompt = (
        "Score each Pakistani market headline's sentiment for equity investors as "
        "a number from -1 (clearly negative) to 1 (clearly positive), 0 if neutral. "
        "Return ONLY a JSON array of numbers, same order, no prose.\n\n"
        + "\n".join(f"{i+1}. {t}" for i, t in enumerate(titles))
    )
    try:
        import requests
        resp = requests.post(
            url,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": model, "max_tokens": 500,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=40,
        )
        resp.raise_for_status()
        text = resp.json()["content"][0]["text"]
        scores = json.loads(re.search(r"\[.*\]", text, re.S).group(0))
        out = {}
        for h, s in zip(headlines, scores):
            try:
                out[h["id"]] = max(-1.0, min(1.0, float(s)))
            except (ValueError, TypeError):
                pass
        return out
    except Exception as exc:  # noqa: BLE001 - news sentiment is best-effort
        print(f"News sentiment skipped (non-fatal): {exc}")
        return {}
