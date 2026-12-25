"""Research layer: market regime, sector strength, and (optional) news.

Everything here is CONTEXT that wraps the stock scoring — "is this a good time
to deploy, and which parts of the market are strong?" — plus any recent news on
the names we're about to recommend.

- Market regime & sector strength are computed from the full universe we already
  fetch (no external calls), so they always work.
- News headlines are fetched from public Pakistani market-news sites.
- News *sentiment* scoring is optional and only runs if an LLM API key is set
  (see news.py); without it we still show the headlines.
"""
from __future__ import annotations

from statistics import mean, median


def market_breadth(quotes) -> dict:
    adv = sum(1 for q in quotes if q.change and q.change > 0)
    dec = sum(1 for q in quotes if q.change and q.change < 0)
    pct_pos = (adv / (adv + dec) * 100.0) if (adv + dec) else 50.0
    return {"advancers": adv, "decliners": dec, "pct_positive": round(pct_pos, 1)}


def _change_pct(q) -> float | None:
    if q.ldcp and q.current and q.ldcp != 0:
        return (q.current / q.ldcp - 1.0) * 100.0
    return None


def market_proxy_return(quotes) -> float | None:
    """Robust 'market' daily return = median % change of actively-traded names."""
    rets = [_change_pct(q) for q in quotes if q.volume and q.volume > 0]
    rets = [r for r in rets if r is not None]
    return round(median(rets), 3) if rets else None


def market_regime(breadth: dict, proxy_level: float | None,
                  proxy_sma: float | None) -> dict:
    """Combine breadth and the proxy index vs its trend into a simple regime."""
    score = 0
    if breadth["pct_positive"] >= 55:
        score += 1
    elif breadth["pct_positive"] <= 45:
        score -= 1
    if proxy_level is not None and proxy_sma is not None:
        if proxy_level >= proxy_sma:
            score += 1
        else:
            score -= 1
    label = "risk-on" if score >= 1 else "risk-off" if score <= -1 else "neutral"
    note = {
        "risk-on": "Market broadly firm — reasonable to deploy this month's full amount.",
        "neutral": "Mixed market — deploy as normal; nothing unusual.",
        "risk-off": "Market soft/weak — consider deploying part now and keeping some cash in reserve.",
    }[label]
    return {"label": label, "score": score, "note": note}


def sector_strength(quotes, sector_of: dict[str, str], top_n: int = 5) -> dict:
    """Average daily % change by sector, ranked. Needs the sector map."""
    buckets: dict[str, list[float]] = {}
    for q in quotes:
        sec = sector_of.get(q.symbol)
        r = _change_pct(q)
        if sec and sec != "UNKNOWN" and r is not None and q.volume:
            buckets.setdefault(sec, []).append(r)
    ranked = sorted(
        ((sec, round(mean(v), 2), len(v)) for sec, v in buckets.items() if len(v) >= 2),
        key=lambda x: x[1], reverse=True,
    )
    fmt = lambda rows: [{"sector": s, "avg_change_pct": c, "n": n} for s, c, n in rows]
    return {"strongest": fmt(ranked[:top_n]), "weakest": fmt(ranked[-top_n:][::-1])}
