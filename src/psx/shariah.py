"""Build and cache the Shariah-compliant universe of PSX.

For a Shariah-only, long-term investor we must know which companies are
Shariah-compliant. Compliance is screened quarterly/half-yearly, so this is NOT
a daily job — it runs weekly as a batch and is cached to
``data/shariah_universe.json``. The daily job just reads that cache.

Source: each company's Sarmaaya page (``sarmaaya.pk/stocks/<SYMBOL>``), which
states in plain text e.g. "MEBL is shariah compliant" or
"UBL is not shariah compliant", and the sector e.g. "under the
COMMERCIAL BANKS sector".
"""
from __future__ import annotations

import re
import json
import time
import html
from pathlib import Path

from .http import make_session, get

STOCK_URL = "https://sarmaaya.pk/stocks/{symbol}"

# "<SYM> is [not] shariah compliant"  — Sarmaaya variously spells it "shariah"
# or "shairah", so match any single sh-word before "compliant".
_COMPLIANT_RE = re.compile(
    r"\bis\s+(not\s+)?sh\w+\s+compliant", re.I
)
_SECTOR_RE = re.compile(r"under the\s+([A-Z][A-Z &/,'-]+?)\s+sector", re.I)


def classify_page(raw: str) -> tuple[bool | None, str | None]:
    """Return (is_compliant, sector) parsed from a Sarmaaya stock page."""
    compliant: bool | None = None
    m = _COMPLIANT_RE.search(raw)
    if m:
        compliant = m.group(1) is None  # group(1) == "not " when non-compliant
    sector = None
    sm = _SECTOR_RE.search(raw)
    if sm:
        sector = html.unescape(sm.group(1)).strip().upper()
    return compliant, sector


def classify_symbol(session, symbol: str) -> tuple[bool | None, str | None]:
    try:
        resp = get(session, STOCK_URL.format(symbol=symbol), retries=3)
    except Exception:
        return None, None
    return classify_page(resp.text)


def build_universe(symbols: list[str], *, session=None, pause: float = 0.25,
                   log_every: int = 25) -> dict[str, dict]:
    """Classify every symbol. Returns {symbol: {compliant, sector}}."""
    session = session or make_session()
    out: dict[str, dict] = {}
    total = len(symbols)
    for i, sym in enumerate(sorted(symbols), 1):
        compliant, sector = classify_symbol(session, sym)
        out[sym] = {"compliant": compliant, "sector": sector}
        if i % log_every == 0 or i == total:
            n_ok = sum(1 for v in out.values() if v["compliant"] is True)
            print(f"  [{i}/{total}] classified — {n_ok} compliant so far", flush=True)
        time.sleep(pause)
    return out


def save_universe(universe: dict[str, dict], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count_total": len(universe),
        "count_compliant": sum(1 for v in universe.values() if v["compliant"] is True),
        "stocks": universe,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True))


def load_universe(path: str | Path) -> dict:
    return json.loads(Path(path).read_text())


def compliant_symbols(universe_payload: dict) -> set[str]:
    return {
        sym for sym, v in universe_payload.get("stocks", {}).items()
        if v.get("compliant") is True
    }


if __name__ == "__main__":  # quick smoke test on a few known symbols
    s = make_session()
    for sym in ("MEBL", "UBL", "HBL", "PAKT", "EFERT", "OGDC", "SYS"):
        print(sym, classify_symbol(s, sym))
