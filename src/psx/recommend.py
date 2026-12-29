"""Turn scores into concrete monthly actions for a DCA investor.

Given this month's cash, the scored eligible universe, and your current
holdings, decide:
  • BUY   — which 1–2 top names to put this month's contribution into, how many
            shares and the rupee amount (respecting per-stock / per-sector caps).
  • TRIM  — holdings that have grown past their weight cap.
  • REVIEW/SELL — holdings that turned Shariah non-compliant, fell out of the
            eligible set, or broke their long-term trend.
  • HOLD  — everything else.
Every action carries a plain-English reason.
"""
from __future__ import annotations

import json
import math
from pathlib import Path


def load_portfolio(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {"cash_pkr": 0.0, "holdings": {}}
    return json.loads(p.read_text())


def portfolio_value(portfolio: dict, price_by_symbol: dict[str, float]) -> float:
    total = float(portfolio.get("cash_pkr", 0.0))
    for sym, h in portfolio.get("holdings", {}).items():
        px = price_by_symbol.get(sym)
        if px:
            total += h.get("shares", 0) * px
    return total


def compute_pnl(portfolio: dict, price_by_symbol: dict[str, float],
                name_by_symbol: dict[str, str] | None = None) -> dict:
    """Per-holding and total profit/loss, using avg_cost from portfolio.json.

    Returns holdings with current value, cost basis, unrealised P&L (Rs & %),
    plus portfolio totals: invested, market value, cash, total P&L and return %.
    """
    name_by_symbol = name_by_symbol or {}
    rows: list[dict] = []
    total_cost = total_mkt = 0.0
    for sym, h in portfolio.get("holdings", {}).items():
        shares = h.get("shares", 0)
        if shares <= 0:
            continue
        price = price_by_symbol.get(sym)
        avg_cost = h.get("avg_cost")
        mkt = shares * price if price else None
        cost = shares * avg_cost if avg_cost else None
        pnl = (mkt - cost) if (mkt is not None and cost is not None) else None
        pnl_pct = (pnl / cost * 100.0) if (pnl is not None and cost) else None
        if mkt is not None:
            total_mkt += mkt
        if cost is not None:
            total_cost += cost
        rows.append({
            "symbol": sym, "name": name_by_symbol.get(sym, sym), "shares": shares,
            "avg_cost": avg_cost, "price": round(price, 2) if price else None,
            "cost": round(cost, 2) if cost is not None else None,
            "value": round(mkt, 2) if mkt is not None else None,
            "pnl": round(pnl, 2) if pnl is not None else None,
            "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
        })
    rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    cash = float(portfolio.get("cash_pkr", 0.0))
    total_pnl = (total_mkt - total_cost) if total_cost else None
    return {
        "holdings": rows,
        "cash_pkr": round(cash, 2),
        "invested_cost": round(total_cost, 2),
        "market_value": round(total_mkt, 2),
        "total_value": round(total_mkt + cash, 2),
        "total_pnl": round(total_pnl, 2) if total_pnl is not None else None,
        "total_return_pct": round(total_pnl / total_cost * 100.0, 2)
                            if total_pnl is not None and total_cost else None,
    }


def build_recommendation(
    scored: list[dict],
    portfolio: dict,
    rules: dict,
    monthly_contribution: float,
    eligible_symbols: set[str],
    compliant_symbols: set[str],
    price_by_symbol: dict[str, float],
) -> dict:
    holdings = portfolio.get("holdings", {})
    pv_now = portfolio_value(portfolio, price_by_symbol)
    # Weight caps are measured against the portfolio you're building TOWARD during
    # accumulation (contribution × horizon), or your real value once it's bigger.
    horizon = int(rules.get("planning_horizon_months", 12))
    pv_base = max(pv_now + monthly_contribution, monthly_contribution * horizon)

    max_stock_val = rules["max_weight_per_stock"] * pv_base
    max_sector_val = rules["max_weight_per_sector"] * pv_base

    # current value already held, per stock and per sector
    held_val: dict[str, float] = {}
    sector_val: dict[str, float] = {}
    sector_of = {c["symbol"]: (c.get("sector") or "UNKNOWN") for c in scored}
    for sym, h in holdings.items():
        px = price_by_symbol.get(sym, 0.0)
        v = h.get("shares", 0) * px
        held_val[sym] = v
        sector_val[sector_of.get(sym, "UNKNOWN")] = \
            sector_val.get(sector_of.get(sym, "UNKNOWN"), 0.0) + v

    # ---- BUY: pick the top names, size them within caps ----------------------
    buys: list[dict] = []
    cash_left = monthly_contribution
    picks_target = int(rules.get("picks_per_month", 2))
    per_pick = monthly_contribution / max(picks_target, 1)

    # Only put real money into names whose fundamentals we can see (if required
    # and we're in fundamentals mode). The watchlist still shows the rest.
    require_fund = bool(rules.get("require_fundamentals_for_picks"))
    fundamentals_mode = any(c.get("has_fundamentals") for c in scored)
    # Don't put fresh money into companies with a trailing loss (negative EPS):
    # their "cheap" P/E is a mirage and the earnings base is shaky. They remain
    # on the watchlist (with a ⚠ loss-making note) so nothing is hidden, but they
    # aren't auto-recommended as a buy. Default on; set false to allow them.
    exclude_loss = rules.get("exclude_lossmaking_for_picks", True)

    # Prefer distinct sectors for this month's picks (pass 1: new sectors only;
    # pass 2: allow a repeat sector only if we still can't fill the quota).
    picked_sectors: set[str] = set()
    for allow_repeat_sector in (False, True):
        for c in scored:
            if len(buys) >= picks_target or cash_left < 1:
                break
            sym = c["symbol"]
            if any(b["symbol"] == sym for b in buys):
                continue
            if require_fund and fundamentals_mode and not c.get("has_fundamentals"):
                continue
            if exclude_loss and c.get("loss_making"):
                continue
            price = price_by_symbol.get(sym)
            if not price or price <= 0:
                continue
            sector = sector_of.get(sym, "UNKNOWN")
            if not allow_repeat_sector and sector in picked_sectors:
                continue
            # headroom under the caps
            stock_room = max_stock_val - held_val.get(sym, 0.0)
            sector_room = max_sector_val - sector_val.get(sector, 0.0)
            budget = min(per_pick if picks_target > 1 else cash_left,
                         cash_left, stock_room, sector_room)
            shares = int(math.floor(budget / price))
            if shares <= 0:
                continue
            cost = shares * price
            buys.append({
                "symbol": sym, "name": c.get("name", sym), "sector": sector,
                "price": round(price, 2), "shares": shares, "amount": round(cost, 2),
                "score": c["score"], "reasons": c.get("reasons", []),
            })
            cash_left -= cost
            held_val[sym] = held_val.get(sym, 0.0) + cost
            sector_val[sector] = sector_val.get(sector, 0.0) + cost
            picked_sectors.add(sector)
        if len(buys) >= picks_target or cash_left < 1:
            break

    # ---- holdings review: SELL / TRIM / HOLD ---------------------------------
    reviews: list[dict] = []
    for sym, h in holdings.items():
        shares = h.get("shares", 0)
        price = price_by_symbol.get(sym)
        if shares <= 0:
            continue
        action, reason, severity = "HOLD", "within plan; keep holding", "ok"
        if sym not in compliant_symbols:
            action, severity = "SELL", "high"
            reason = "no longer Shariah-compliant — exit to stay within your mandate"
        elif sym not in eligible_symbols:
            action, severity = "REVIEW", "warn"
            reason = "dropped out of the eligible set (liquidity/price/trend) — review"
        elif price and held_val.get(sym, 0.0) > max_stock_val * 1.05:
            action, severity = "TRIM", "warn"
            over = held_val[sym] - max_stock_val
            trim_sh = int(math.ceil(over / price)) if price else 0
            reason = (f"now > {rules['max_weight_per_stock']:.0%} of the portfolio — "
                      f"trim ~{trim_sh} shares to rebalance")
        reviews.append({
            "symbol": sym, "shares": shares,
            "price": round(price, 2) if price else None,
            "value": round(held_val.get(sym, 0.0), 2),
            "action": action, "reason": reason, "severity": severity,
        })

    return {
        "portfolio_value": round(pv_now, 2),
        "monthly_contribution": monthly_contribution,
        "buys": buys,
        "cash_left_after_buys": round(cash_left, 2),
        "reviews": sorted(reviews, key=lambda r: {"high": 0, "warn": 1, "ok": 2}[r["severity"]]),
        "top_watchlist": [
            {"symbol": c["symbol"], "name": c.get("name", c["symbol"]),
             "sector": c.get("sector"), "score": c["score"],
             "price": price_by_symbol.get(c["symbol"]), "reasons": c.get("reasons", []),
             "loss_making": bool(c.get("loss_making"))}
            for c in scored[:15]
        ],
    }
