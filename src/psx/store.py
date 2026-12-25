"""Persistence: save each day's snapshot and read back price history.

Every run writes data/snapshots/YYYY-MM-DD.csv (one row per company). Committed
to the repo, these snapshots accumulate into the price history the technical
indicators and backtests need — so history grows for free over time.
"""
from __future__ import annotations

import csv
from pathlib import Path
from datetime import date

from .fetch_prices import Quote

FIELDS = ["date", "symbol", "name", "ldcp", "open", "high", "low",
          "current", "change", "volume"]


def snapshot_path(data_dir: str | Path, day: date) -> Path:
    return Path(data_dir) / "snapshots" / f"{day.isoformat()}.csv"


def save_snapshot(quotes: list[Quote], data_dir: str | Path,
                  day: date | None = None) -> Path:
    day = day or date.today()
    path = snapshot_path(data_dir, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for q in quotes:
            row = {"date": day.isoformat(), **q.as_dict()}
            w.writerow(row)
    return path


def load_history(data_dir: str | Path) -> dict[str, list[dict]]:
    """Return {symbol: [rows sorted by date ascending]} across all snapshots."""
    snap_dir = Path(data_dir) / "snapshots"
    hist: dict[str, list[dict]] = {}
    if not snap_dir.exists():
        return hist
    for path in sorted(snap_dir.glob("*.csv")):
        with path.open(newline="") as f:
            for row in csv.DictReader(f):
                sym = row["symbol"]
                rec = {
                    "date": row["date"],
                    "close": _f(row.get("current")),
                    "high": _f(row.get("high")),
                    "low": _f(row.get("low")),
                    "volume": _f(row.get("volume")),
                }
                if rec["close"] is not None:
                    hist.setdefault(sym, []).append(rec)
    for sym in hist:
        hist[sym].sort(key=lambda r: r["date"])
    return hist


def closes(history_rows: list[dict]) -> list[float]:
    return [r["close"] for r in history_rows if r["close"] is not None]


def _f(x) -> float | None:
    if x is None or x == "":
        return None
    try:
        return float(x)
    except ValueError:
        return None
