"""Daily pipeline: fetch → store → score → recommend → report → email.

Run by the daily GitHub Action after PSX close, and runnable locally:
    PYTHONPATH=src python -m psx.run_daily
"""
from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timezone

import yaml

import json

from . import __version__
from .fetch_prices import fetch_quotes
from .store import save_snapshot, load_history
from .indicators import compute as compute_indicators
from .shariah import load_universe, compliant_symbols
from .score import score_universe
from .recommend import load_portfolio, build_recommendation, compute_pnl
from .report import (write_payload, render_dashboard_html, render_email_html)
from .mailer import send_email

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def _load_portfolio_history() -> list[dict]:
    import csv
    path = DATA / "portfolio_history.csv"
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _log_portfolio_history(pnl: dict, day) -> None:
    """Append today's portfolio totals to data/portfolio_history.csv."""
    import csv
    path = DATA / "portfolio_history.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "invested_cost", "market_value", "cash",
                        "total_value", "total_pnl", "total_return_pct"])
        w.writerow([day.isoformat(), pnl["invested_cost"], pnl["market_value"],
                    pnl["cash_pkr"], pnl["total_value"], pnl["total_pnl"],
                    pnl["total_return_pct"]])


def eligible(sym, ind, price, compliant, rules) -> bool:
    if sym not in compliant:
        return False
    if sym in set(rules.get("exclude_symbols", [])):
        return False
    if price is None or price < rules.get("min_price_pkr", 0):
        return False
    avg_vol = ind.get("avg_volume")
    daily_value = (avg_vol or 0) * (price or 0)
    if daily_value < rules.get("min_avg_daily_value_pkr", 0):
        return False
    return True


def main() -> int:
    cfg = load_config()
    rules = cfg["rules"]
    today = datetime.now(timezone.utc).date()

    print(f"PSX Daily Advisor v{__version__} — {today}")
    quotes = fetch_quotes()
    print(f"Fetched {len(quotes)} companies.")
    save_snapshot(quotes, DATA, today)

    history = load_history(DATA)
    sessions = max((len(v) for v in history.values()), default=0)
    print(f"Price history now spans {sessions} session(s).")

    # Shariah universe (cached weekly). If missing, nothing is eligible.
    uni_path = DATA / "shariah_universe.json"
    if uni_path.exists():
        uni = load_universe(uni_path)
        compliant = compliant_symbols(uni)
        sector_of = {s: (v.get("sector") or "UNKNOWN") for s, v in uni.get("stocks", {}).items()}
    else:
        print("WARNING: no shariah_universe.json yet — run scripts/build_shariah_universe.py")
        compliant, sector_of = set(), {}

    # Fundamentals (cached weekly by scripts/build_fundamentals.js). Optional.
    fund_path = DATA / "fundamentals.json"
    fund_by_symbol = {}
    if fund_path.exists():
        fund_by_symbol = json.loads(fund_path.read_text()).get("stocks", {})
        n_fund = sum(1 for v in fund_by_symbol.values() if v and v.get("pe") is not None)
        print(f"Fundamentals loaded for {n_fund} companies.")
    else:
        print("No fundamentals.json yet — scoring on technicals only "
              "(run scripts/build_fundamentals.js to add value/income factors).")

    price_by_symbol = {q.symbol: q.current for q in quotes if q.current}

    # Build candidate list (eligible only)
    candidates = []
    for q in quotes:
        rows = history.get(q.symbol, [])
        ind = compute_indicators(rows)
        if ind.get("price") is None:
            ind["price"] = q.current
        if not ind.get("avg_volume") and q.volume:
            ind["avg_volume"] = q.volume
        if eligible(q.symbol, ind, q.current, compliant, rules):
            fund = fund_by_symbol.get(q.symbol) or None
            candidates.append({
                "symbol": q.symbol, "name": q.name,
                "sector": sector_of.get(q.symbol, "UNKNOWN"),
                "ind": ind, "fund": fund,
            })

    print(f"Eligible (Shariah + liquid + priced): {len(candidates)} companies.")
    scored = score_universe(candidates, cfg["scoring"]["weights"])

    eligible_syms = {c["symbol"] for c in scored}
    portfolio = load_portfolio(DATA / "portfolio.json")
    rec = build_recommendation(
        scored, portfolio, rules,
        float(cfg["investor"]["monthly_contribution_pkr"]),
        eligible_syms, compliant, price_by_symbol,
    )

    # Portfolio profit/loss tracking
    name_by_symbol = {q.symbol: q.name for q in quotes}
    pnl = compute_pnl(portfolio, price_by_symbol, name_by_symbol)
    rec["pnl"] = pnl
    _log_portfolio_history(pnl, today)

    meta = {
        "title": cfg.get("dashboard", {}).get("title", "PSX Daily Advisor"),
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "universe_count": len(quotes),
        "eligible_count": len(scored),
        "compliant_count": len(compliant),
        "history_sessions": sessions,
        "version": __version__,
    }

    history = _load_portfolio_history()
    write_payload(rec, meta, DATA / "latest.json")
    DOCS.mkdir(exist_ok=True)
    (DOCS / "index.html").write_text(render_dashboard_html(rec, meta, history))
    (DOCS / "reports").mkdir(exist_ok=True)
    (DOCS / "reports" / f"{today}.html").write_text(render_dashboard_html(rec, meta, history))

    if cfg.get("email", {}).get("enabled"):
        prefix = cfg["email"].get("subject_prefix", "[PSX Advisor]")
        n = len(rec["buys"])
        subject = f"{prefix} {today} — {n} buy{'s' if n != 1 else ''}, " \
                  f"{len([r for r in rec['reviews'] if r['action']!='HOLD'])} to review"
        try:
            send_email(subject, render_email_html(rec, meta))
        except Exception as exc:  # noqa: BLE001 - never fail the run on email
            print(f"Email send failed (non-fatal): {exc}")

    # console summary
    print("\n=== TODAY'S PLAN ===")
    for b in rec["buys"]:
        print(f"  BUY {b['shares']:>5} x {b['symbol']:<7} @ Rs {b['price']:<8} = "
              f"Rs {b['amount']:,.0f}  [{b['score']}]")
    if not rec["buys"]:
        print("  (no buy clears the rules today — hold cash)")
    for r in rec["reviews"]:
        if r["action"] != "HOLD":
            print(f"  {r['action']:<6} {r['symbol']:<7} — {r['reason']}")
    print(f"\nDashboard: docs/index.html   Data: data/latest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
