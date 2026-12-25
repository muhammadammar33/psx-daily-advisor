#!/usr/bin/env python3
"""Weekly batch: classify every PSX company as Shariah-compliant or not and
cache the result to data/shariah_universe.json.

Run by the weekly GitHub Action (and once locally to seed the cache).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psx.fetch_prices import fetch_quotes
from psx.shariah import build_universe, save_universe, make_session

OUT = Path(__file__).resolve().parent.parent / "data" / "shariah_universe.json"


def main() -> int:
    session = make_session()
    quotes = fetch_quotes(session)
    symbols = [q.symbol for q in quotes]
    print(f"Classifying {len(symbols)} PSX companies for Shariah compliance...")
    universe = build_universe(symbols, session=session)
    save_universe(universe, OUT)
    compliant = sum(1 for v in universe.values() if v["compliant"] is True)
    noncompliant = sum(1 for v in universe.values() if v["compliant"] is False)
    unknown = sum(1 for v in universe.values() if v["compliant"] is None)
    print(f"\nDone. Compliant={compliant}  Non-compliant={noncompliant}  "
          f"Unknown={unknown}")
    print(f"Saved -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
