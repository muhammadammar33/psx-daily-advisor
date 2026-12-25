"""Technical indicators computed in pure Python from accumulated history.

Everything returns None when there isn't enough history yet, so the scorer can
degrade gracefully in the early weeks and lean more on fundamentals/liquidity.
"""
from __future__ import annotations

from statistics import mean, pstdev


def sma(values: list[float], window: int) -> float | None:
    if len(values) < window:
        return None
    return mean(values[-window:])


def pct_return(values: list[float], window: int) -> float | None:
    """Percent change over the last `window` sessions."""
    if len(values) <= window or values[-1 - window] == 0:
        return None
    return (values[-1] / values[-1 - window] - 1.0) * 100.0


def rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) < period + 1:
        return None
    gains, losses = [], []
    for i in range(-period, 0):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain = mean(gains)
    avg_loss = mean(losses)
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def volatility(values: list[float], window: int = 20) -> float | None:
    """Annualised-ish daily-return volatility (%), over `window` sessions."""
    if len(values) < window + 1:
        return None
    rets = [
        (values[i] / values[i - 1] - 1.0)
        for i in range(len(values) - window, len(values))
        if values[i - 1]
    ]
    if len(rets) < 2:
        return None
    return pstdev(rets) * 100.0


def drawdown_from_high(values: list[float]) -> float | None:
    """How far below the highest observed close we are now (%, negative)."""
    if len(values) < 2:
        return None
    peak = max(values)
    if peak == 0:
        return None
    return (values[-1] / peak - 1.0) * 100.0


def compute(history_rows: list[dict]) -> dict:
    """Compute all indicators for one company's history."""
    closes = [r["close"] for r in history_rows if r["close"] is not None]
    vols = [r["volume"] for r in history_rows if r["volume"] is not None]
    n = len(closes)
    price = closes[-1] if closes else None

    sma50 = sma(closes, 50)
    sma200 = sma(closes, 200)
    # Short-history fallback: use the longest window we can actually fill.
    trend_ref = (sma200 or sma50 or sma(closes, 20)
                 or sma(closes, 10) or sma(closes, 5))

    above_trend = None
    if price is not None and trend_ref is not None:
        above_trend = price >= trend_ref

    return {
        "sessions": n,
        "price": price,
        "sma50": sma50,
        "sma200": sma200,
        "trend_ref": trend_ref,
        "above_trend": above_trend,
        "ret_1m": pct_return(closes, 21),
        "ret_3m": pct_return(closes, 63),
        "ret_6m": pct_return(closes, 126),
        "rsi14": rsi(closes, 14),
        "volatility20": volatility(closes, 20),
        "drawdown_from_high": drawdown_from_high(closes),
        "avg_volume": mean(vols[-20:]) if len(vols) >= 1 else None,
    }
