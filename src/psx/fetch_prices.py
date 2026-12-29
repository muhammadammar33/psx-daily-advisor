"""Fetch the full PSX cash-market snapshot (every listed company).

Primary source: https://www.psx.com.pk/market-summary/  (works from anywhere,
returns one big HTML table of all scrips). We parse it into clean records.

The official data portal dps.psx.com.pk has a richer JSON API but is not
reachable from every environment (it was blocked from the dev container), so we
rely on the always-available market-summary page.

Each record: symbol, name, ldcp, open, high, low, current, change, volume.
  - ldcp    = last day close price (previous session's close)
  - current = latest / closing price for the session
  - change  = current - ldcp
"""
from __future__ import annotations

import re
import html
from dataclasses import dataclass, asdict

from .http import make_session, get

MARKET_SUMMARY_URL = "https://www.psx.com.pk/market-summary/"

# A futures contract symbol looks like "ENGRO-JAN" / "OGDC-DEC" (trailing -MON).
_FUTURES_RE = re.compile(r"-[A-Z]{3}$")
_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_SRIP_RE = re.compile(r'data-srip="([^"]+)"[^>]*>(.*?)</td>', re.S)
_TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@dataclass
class Quote:
    symbol: str
    name: str
    ldcp: float | None
    open: float | None
    high: float | None
    low: float | None
    current: float | None
    change: float | None
    volume: float | None

    def as_dict(self) -> dict:
        return asdict(self)


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", text))).strip()


def _num(text: str) -> float | None:
    t = _clean(text).replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def parse_market_summary(raw: str) -> list[Quote]:
    """Parse the market-summary HTML into Quote records (cash equities only)."""
    quotes: list[Quote] = []
    for row in _ROW_RE.findall(raw):
        m = _SRIP_RE.search(row)
        if not m:
            continue
        symbol = m.group(1).strip()
        if _FUTURES_RE.search(symbol):
            continue  # skip futures contracts, keep the cash market
        name = _clean(m.group(2))
        # Numeric cells that follow the symbol cell, in order:
        # LDCP, OPEN, HIGH, LOW, CURRENT, CHANGE, VOLUME
        after = row[m.end():]
        nums = [_num(c) for c in _TD_RE.findall(after)]
        nums = [n for n in nums if n is not None]
        if len(nums) < 6:
            continue
        quotes.append(
            Quote(
                symbol=symbol,
                name=name,
                ldcp=nums[0],
                open=nums[1],
                high=nums[2],
                low=nums[3],
                current=nums[4],
                change=nums[5],
                volume=nums[6] if len(nums) > 6 else None,
            )
        )
    return quotes


class MarketClosed(RuntimeError):
    """Raised when the PSX summary carries no usable trading data — a weekend, a
    public holiday, a source outage, or a degraded/partial feed. Distinct from a
    parser/layout break so the daily job can skip quietly instead of failing."""


# A healthy PSX cash session lists several hundred scrips (typically 400–520).
# We only publish recommendations off a reasonably complete snapshot, so a
# thin/intermittent feed can't push unrepresentative picks to real money.
MIN_COMPLETE = 250


def fetch_quotes(session=None, min_complete: int = MIN_COMPLETE) -> list[Quote]:
    """Download and parse the full PSX cash-market snapshot.

    Raises MarketClosed when there's nothing usable to act on (empty or thin
    feed) and RuntimeError only when the page clearly changed shape (rows are
    present but none parse) — the one case that needs a human to fix the parser.
    """
    session = session or make_session()
    resp = get(session, MARKET_SUMMARY_URL)
    quotes = parse_market_summary(resp.text)
    if len(quotes) >= min_complete:
        return quotes
    # Below the completeness floor — figure out which kind of "not enough":
    # the page keys each scrip on a data-srip="..." attribute.
    srip_markers = resp.text.count('data-srip="')
    if srip_markers == 0:
        raise MarketClosed(
            "PSX market summary has no trading rows — market appears closed "
            "(weekend/holiday) or the source is temporarily unavailable."
        )
    if not quotes:
        # Rows are present but none parsed → the layout changed. Surface it.
        raise RuntimeError(
            f"Parsed 0 quotes from {srip_markers} data-srip rows — the PSX "
            "layout likely changed. Check fetch_prices.parse_market_summary."
        )
    # Some parsed, but well under a healthy session. Treat as a degraded/partial
    # feed and skip rather than recommend off an unrepresentative universe.
    raise MarketClosed(
        f"Only {len(quotes)} companies in the feed (healthy sessions list "
        f"{min_complete}+) — treating as an incomplete snapshot and skipping."
    )


if __name__ == "__main__":
    qs = fetch_quotes()
    print(f"Fetched {len(qs)} cash-market companies.")
    traded = sum(1 for q in qs if q.volume)
    total_vol = sum(q.volume for q in qs if q.volume)
    print(f"Actively traded: {traded}  |  Total volume: {total_vol:,.0f} shares")
    print("\nSample blue chips:")
    for want in ("OGDC", "ENGRO", "LUCK", "MARI", "MEBL", "SYS", "HUBC"):
        for q in qs:
            if q.symbol == want:
                print(f"  {q.symbol:7} {q.name[:24]:24} close={q.current:>9} "
                      f"chg={q.change:>7} vol={int(q.volume or 0):>12,}")
                break
