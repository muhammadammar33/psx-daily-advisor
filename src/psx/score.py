"""Score the eligible (Shariah-compliant, liquid) universe.

Each factor yields a 0–100 sub-score, or None when the data isn't there yet.
The final score is the weighted average over whatever factors ARE available
(weights re-normalised), so the system is useful from day one and gets sharper
as price history accumulates and fundamentals are added (v1.1).

Some factors are cross-sectional (ranked against the rest of the universe), so
we score the whole candidate list together, not one stock at a time.
"""
from __future__ import annotations


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _percentile_ranks(values: dict[str, float]) -> dict[str, float]:
    """Map {key: value} -> {key: 0..100 percentile} (higher value = higher)."""
    if not values:
        return {}
    ordered = sorted(values.items(), key=lambda kv: kv[1])
    n = len(ordered)
    out = {}
    for i, (k, _) in enumerate(ordered):
        out[k] = 100.0 * (i / (n - 1)) if n > 1 else 50.0
    return out


def score_universe(candidates: list[dict], weights: dict[str, float]) -> list[dict]:
    """candidates: list of {symbol, sector, price, ind (indicators), fund (opt)}.
    Returns the same list with 'score', 'subscores', and 'reasons' added,
    sorted best-first.
    """
    # --- cross-sectional inputs ------------------------------------------------
    mom_raw, liq_raw, val_raw, inc_raw = {}, {}, {}, {}
    for c in candidates:
        sym, ind, fund = c["symbol"], c["ind"], c.get("fund") or {}
        mom = _blend(ind.get("ret_6m"), ind.get("ret_3m"))
        if mom is not None:
            mom_raw[sym] = mom
        if ind.get("price") and ind.get("avg_volume"):
            # log-ish liquidity via traded value
            liq_raw[sym] = ind["price"] * ind["avg_volume"]
        if fund.get("pe") and fund["pe"] > 0:
            val_raw[sym] = -fund["pe"]          # cheaper (lower P/E) ranks higher
        if fund.get("dividend_yield") is not None:
            inc_raw[sym] = fund["dividend_yield"]

    mom_rank = _percentile_ranks(mom_raw)
    liq_rank = _percentile_ranks(liq_raw)
    val_rank = _percentile_ranks(val_raw)
    inc_rank = _percentile_ranks(inc_raw)

    for c in candidates:
        sym, ind = c["symbol"], c["ind"]
        subs: dict[str, float | None] = {}
        reasons: list[str] = []

        # trend (absolute): price vs long-term moving average
        subs["trend"] = _trend_score(ind, reasons)
        # momentum (relative)
        subs["momentum"] = mom_rank.get(sym)
        if sym in mom_raw:
            reasons.append(f"6-month price move {mom_raw[sym]:+.0f}% "
                           f"({'strong' if mom_rank[sym] >= 66 else 'weak' if mom_rank[sym] <= 33 else 'average'} vs market)")
        # value / income (fundamentals — v1.1)
        subs["value"] = val_rank.get(sym)
        subs["income"] = inc_rank.get(sym)
        fund = c.get("fund") or {}
        if sym in val_raw:
            reasons.append(f"P/E {fund['pe']:.1f} "
                           f"({'cheap' if val_rank[sym] >= 66 else 'pricey' if val_rank[sym] <= 33 else 'fair'} vs market)")
        if sym in inc_raw:
            reasons.append(f"dividend yield {fund['dividend_yield']:.1f}%")
        # liquidity (relative)
        subs["liquidity"] = liq_rank.get(sym)
        if sym in liq_raw:
            tier = ("highly liquid" if liq_rank[sym] >= 66
                    else "thinly traded" if liq_rank[sym] <= 33 else "moderately liquid")
            reasons.append(f"{tier} (easy to buy/sell)")

        # If neither trend nor momentum has data yet, say so plainly rather than
        # implying a conviction the data can't yet support.
        if subs["trend"] is None and subs["momentum"] is None:
            reasons.append("ranked on size/liquidity while price history builds")

        c["subscores"] = subs
        c["score"] = _weighted(subs, weights)
        c["reasons"] = reasons

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def _blend(a: float | None, b: float | None) -> float | None:
    vals = [v for v in (a, b) if v is not None]
    return sum(vals) / len(vals) if vals else None


def _trend_score(ind: dict, reasons: list[str]) -> float | None:
    price, ref = ind.get("price"), ind.get("trend_ref")
    if price is None or ref is None or ref == 0:
        return None
    ratio = price / ref - 1.0
    if ind.get("sma200"):
        label = "above its 200-day average" if ratio >= 0 else "below its 200-day average"
    else:
        label = "in an uptrend" if ratio >= 0 else "in a downtrend"
    reasons.append(f"{label} ({ratio:+.0%})")
    return _clip(50.0 + ratio * 400.0, 0.0, 100.0)


def _weighted(subs: dict[str, float | None], weights: dict[str, float]) -> float:
    num = den = 0.0
    for factor, w in weights.items():
        s = subs.get(factor)
        if s is not None:
            num += w * s
            den += w
    return round(num / den, 1) if den else 0.0
