"""Two honest strategy tests on 5y of PSX history (reuses backtest.py's loader):

  A) DCA SIMULATION — the real thing you'll do: invest a fixed amount each month,
     buy the top-N picks in whole shares, accumulate, never sell. Measures the
     realised money-weighted return and the drawdown of your actual portfolio,
     vs doing the same DCA into the whole market.

  B) FACTOR DIRECTION — point-in-time, price-only: does a MOMENTUM tilt or a
     CONTRARIAN/VALUE tilt (buy beaten-down names) work better on PSX, and does
     blending them (like the live model blends trend + value) help? This can't
     use P/E or dividend yield (no point-in-time fundamentals), so it tests the
     *direction*, not the exact live score.

Same caveats as BACKTEST.md: survivorship bias, today's Shariah list, price only.
Run:  python scripts/backtest_strategy.py
"""
from __future__ import annotations
import statistics as st
from datetime import datetime, timezone

import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from backtest import download, load, asof, pctile, fwd, DAY  # noqa: E402


def factors(series, t):
    """Return per-symbol dict of point-in-time factors (price-only)."""
    rows_out = []
    for sym, rows in series.items():
        s = asof(rows, t)
        if len(s) < 252:
            continue
        closes = [r["close"] for r in s]
        price = closes[-1]
        if price <= 5:
            continue
        sma = st.mean(closes[-200:]) if len(closes) >= 200 else st.mean(closes)
        s6 = asof(rows, t - 182 * DAY)
        s12 = asof(rows, t - 365 * DAY)
        if not s6 or not s12:
            continue
        avgval = st.mean([r["close"] * r["vol"] for r in s[-60:]])
        if avgval < 1_000_000:
            continue
        hi52 = max(closes[-252:])
        rows_out.append(dict(sym=sym, price=price, trend=price / sma - 1,
                             mom6=price / s6[-1]["close"] - 1,
                             mom12=price / s12[-1]["close"] - 1,
                             below_high=price / hi52 - 1, liq=avgval))
    return rows_out


def rank(rows, key):
    if len(rows) < 10:
        return []
    pr = {}
    for f, inv in [("trend", 1), ("mom6", 1), ("mom12", 1),
                   ("below_high", 1), ("liq", 1)]:
        vals = [r[f] * inv for r in rows]
        p = pctile(vals)
        for i, r in enumerate(rows):
            r.setdefault("_p", {})[f] = p[i]
    scored = [(r["sym"], key(r["_p"]), r["price"]) for r in rows]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored


SCORERS = {
    "momentum":   lambda p: 0.5 * p["trend"] + 0.25 * p["mom6"] + 0.25 * p["liq"],
    "contrarian": lambda p: 0.6 * (1 - p["mom12"]) + 0.4 * p["liq"],
    "blend":      lambda p: 0.35 * p["trend"] + 0.3 * (1 - p["mom12"])
                            + 0.1 * p["mom6"] + 0.25 * p["liq"],
}


def rebal_dates(series):
    dates = sorted({r["date"] for rows in series.values() for r in rows})
    out, seen = [], set()
    for d in dates:
        dt = datetime.fromtimestamp(d, tz=timezone.utc)
        if dt.year >= 2023 and (dt.year, dt.month) not in seen:
            seen.add((dt.year, dt.month)); out.append(d)
    return out, dates[-1]


def maxdd(curve):
    peak = 0.0; dd = 0.0
    for v in curve:
        peak = max(peak, v)
        if peak > 0:
            dd = min(dd, v / peak - 1)
    return dd


def dca_sim(series, rebal, scorer, N=2, monthly=7500.0):
    """Simulate real DCA: each month add cash, buy top-N whole shares, hold."""
    holdings = {}       # sym -> shares
    invested = 0.0
    curve, inv_curve = [], []
    for k, t in enumerate(rebal):
        invested += monthly
        rows = factors(series, t)
        ranked = rank(rows, scorer)
        picks = [(s, pr) for s, _, pr in ranked[:N]]
        # split this month's cash across picks, buy whole shares
        if picks:
            per = monthly / len(picks)
            for sym, price in picks:
                sh = int(per // price)
                if sh > 0:
                    holdings[sym] = holdings.get(sym, 0) + sh
        # mark-to-market portfolio value at t
        val = 0.0
        for sym, sh in holdings.items():
            s = asof(series[sym], t)
            if s:
                val += sh * s[-1]["close"]
        curve.append(val); inv_curve.append(invested)
    final_val = curve[-1]
    # money-weighted-ish: total return on total invested
    tot_ret = final_val / invested - 1
    # drawdown on (value / invested) ratio to strip out the steady contributions
    ratio = [c / i for c, i in zip(curve, inv_curve)]
    return dict(invested=invested, final=final_val, tot_ret=tot_ret,
                dd=maxdd(ratio), names=len(holdings))


def main():
    download(); series = load()
    rebal, end = rebal_dates(series)
    print(f"loaded {len(series)} symbols | {len(rebal)} months 2023-01..2026-12\n")

    print("=== A) DCA SIMULATION (invest Rs 7,500/mo, buy top-2, accumulate, hold) ===")
    print(f"{'strategy':>12}{'invested':>12}{'final value':>14}{'total return':>14}"
          f"{'worst dip':>11}{'#names':>8}")
    for name, sc in SCORERS.items():
        r = dca_sim(series, rebal, sc)
        print(f"{name:>12}{r['invested']:>12,.0f}{r['final']:>14,.0f}"
              f"{r['tot_ret']:>+13.0%}{r['dd']:>11.0%}{r['names']:>8}")
    # market DCA benchmark: spread each month's cash across ALL eligible
    def mkt_dca(monthly=7500.0):
        holdings = {}; invested = 0.0; curve = []; inv = []
        for t in rebal:
            invested += monthly
            rows = factors(series, t)
            if rows:
                per = monthly / len(rows)
                for r in rows:
                    sh = per / r["price"]
                    holdings[r["sym"]] = holdings.get(r["sym"], 0) + sh
            val = sum(sh * (asof(series[s], t)[-1]["close"])
                      for s, sh in holdings.items() if asof(series[s], t))
            curve.append(val); inv.append(invested)
        return invested, curve[-1], curve[-1] / invested - 1, maxdd(
            [c / i for c, i in zip(curve, inv)])
    mi, mf, mr, md = mkt_dca()
    print(f"{'market(all)':>12}{mi:>12,.0f}{mf:>14,.0f}{mr:>+13.0%}{md:>11.0%}"
          f"{len(series):>8}")

    print("\n=== B) FACTOR DIRECTION (top-2 monthly, 6-month forward up-rate) ===")
    for name, sc in SCORERS.items():
        ph = pt = 0
        for t0 in rebal:
            if t0 + 182 * DAY > end:
                break
            ranked = rank(factors(series, t0), sc)
            for sym, _, _ in ranked[:2]:
                r = fwd(series, sym, t0, t0 + 182 * DAY)
                if r is not None:
                    pt += 1; ph += r > 0
        if pt:
            print(f"  {name:>12}: 6-month up-rate {ph/pt:.0%} (n={pt})")
    print("\n(Market 6-month base up-rate was ~65% — see BACKTEST.md.)")


if __name__ == "__main__":
    main()
