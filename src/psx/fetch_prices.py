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


def fetch_quotes(session=None) -> list[Quote]:
    """Download and parse the full PSX cash-market snapshot."""
    session = session or make_session()
    resp = get(session, MARKET_SUMMARY_URL)
    quotes = parse_market_summary(resp.text)
    if len(quotes) < 100:
        raise RuntimeError(
            f"Only parsed {len(quotes)} quotes — the PSX page layout may have "
            "changed. Check fetch_prices.parse_market_summary."
        )
    return quotes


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
