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
from .fetch_prices import fetch_quotes, MarketClosed
from .store import save_snapshot, load_history
from .indicators import compute as compute_indicators
from .shariah import load_universe, compliant_symbols
from .score import score_universe
from .recommend import load_portfolio, build_recommendation, compute_pnl
from . import research, news
from .indicators import sma as _sma
from .report import (write_payload, render_dashboard_html, render_email_html)
from .mailer import send_email

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def _snapshot_fundamentals(fund_by_symbol: dict, price_by_symbol: dict, day):
    """Archive a dated, point-in-time fundamentals snapshot (one per day).

    Fundamentals as-known today + today's price, so a future backtest can compute
    the real value/income tilt on data that was actually available at the time.
    """
    out = DATA / "fundamentals_snapshots"
    out.mkdir(exist_ok=True)
    fp = out / f"{day.isoformat()}.json"
    if fp.exists():
        return
    rows = {}
    for sym, f in fund_by_symbol.items():
        if not f:
            continue
        rows[sym] = {"pe": f.get("pe"), "dividend_yield": f.get("dividend_yield"),
                     "eps": f.get("eps"), "price_to_book": f.get("price_to_book"),
                     "price": price_by_symbol.get(sym)}
    fp.write_text(json.dumps({"date": day.isoformat(), "stocks": rows}))
    print(f"Archived point-in-time fundamentals snapshot ({len(rows)} names).")


def _update_market_history(breadth: dict, proxy_ret: float | None, day):
    """Record today's market stats (idempotent per day), return (level, sma20)."""
    import csv
    path = DATA / "market_history.csv"
    rows = []
    if path.exists():
        with path.open(newline="") as f:
            rows = list(csv.DictReader(f))
    # Drop any existing row for today so re-runs don't double-count the index.
    today_iso = day.isoformat()
    rows = [r for r in rows if r["date"] != today_iso]
    prev_level = float(rows[-1]["proxy_level"]) if rows else 1000.0
    level = round(prev_level * (1 + (proxy_ret or 0) / 100.0), 2)
    rows.append({"date": today_iso, "pct_positive": breadth["pct_positive"],
                 "proxy_return": proxy_ret if proxy_ret is not None else "",
                 "proxy_level": level})
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "pct_positive", "proxy_return", "proxy_level"])
        w.writeheader()
        w.writerows(rows)
    return level, _sma([float(r["proxy_level"]) for r in rows], 20)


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
    try:
        quotes = fetch_quotes()
    except MarketClosed as exc:
        # Non-trading day (weekend/holiday) or a brief source outage: there's
        # nothing new to compute. Leave the last good dashboard/report in place
        # and exit cleanly so the workflow stays green and no error email fires.
        print(f"Market closed / no data — {exc}")
        print("Keeping the previous report unchanged. Nothing to do today.")
        return 0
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
    if fund_by_symbol:
        _snapshot_fundamentals(fund_by_symbol, price_by_symbol, today)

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
    # Flag any held position whose latest fundamentals show a trailing loss
    # (negative EPS), so the dashboard can badge it — the same earnings-quality
    # caution the recommender applies to new picks, surfaced for what you own.
    for h in pnl.get("holdings", []):
        f = fund_by_symbol.get(h["symbol"]) or {}
        eps = f.get("eps")
        h["loss_making"] = eps is not None and eps <= 0
        h["eps"] = eps
    rec["pnl"] = pnl
    rec["portfolio"] = portfolio          # for the dashboard portfolio editor
    rec["prices"] = {s: round(p, 2) for s, p in price_by_symbol.items()}
    _log_portfolio_history(pnl, today)

    meta = {
        "title": cfg.get("dashboard", {}).get("title", "PSX Daily Advisor"),
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "universe_count": len(quotes),
        "eligible_count": len(scored),
        "compliant_count": len(compliant),
        "history_sessions": sessions,
        "version": __version__,
        "github_repo": cfg.get("dashboard", {}).get("github_repo", ""),
    }

    # ---- research layer: market regime, sector strength, news ----------------
    breadth = research.market_breadth(quotes)
    proxy_ret = research.market_proxy_return(quotes)
    proxy_level, proxy_sma = _update_market_history(breadth, proxy_ret, today)
    regime = research.market_regime(breadth, proxy_level, proxy_sma)
    sectors = research.sector_strength(quotes, sector_of)
    try:
        headlines = news.pakistan_relevant(news.fetch_headlines(limit=60))
    except Exception as exc:  # noqa: BLE001 - news is best-effort context
        print(f"News fetch skipped (non-fatal): {exc}")
        headlines = []
    sentiment = news.score_sentiment(headlines)
    research_ctx = {
        "regime": regime, "breadth": breadth,
        "proxy_level": round(proxy_level, 1),
        "sectors": sectors,
        "news": headlines[:8],
        "sentiment_avg": (round(sum(sentiment.values()) / len(sentiment), 2)
                          if sentiment else None),
    }
    rec["research"] = research_ctx
    print(f"Market regime: {regime['label']} | breadth {breadth['pct_positive']}% positive"
          + (f" | news sentiment {research_ctx['sentiment_avg']:+}" if sentiment else ""))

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
