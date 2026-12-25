"""Walk-forward backtest of the price-based signals on multi-year PSX history.

HONESTY NOTES — read before trusting any number this prints:
  * It tests ONLY the price signals (trend / momentum / liquidity), which are
    ~40% of the live score. The value/income tilt (60%) needs point-in-time
    fundamentals we don't have, so it is NOT validated here.
  * Universe = TODAY's liquid Shariah-compliant names → survivorship bias
    (names that delisted or failed are missing), which flatters results.
  * Shariah status is today's, not point-in-time.
  * History is daily EOD from scstrade.com; quality is assumed, not audited.
So: indicative, not a promise. Markets are not >90% predictable — see the
monthly hit-rate it prints (it sits near a coin flip, as it does for everyone).

Usage:  python scripts/backtest.py        (downloads+caches history, then runs)
"""
from __future__ import annotations
import json, re, time, statistics as st
from pathlib import Path
from datetime import datetime, timezone

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from psx.fetch_prices import fetch_quotes          # noqa: E402
from psx.shariah import load_universe              # noqa: E402
from psx.http import make_session                  # noqa: E402

CACHE = ROOT / "data" / "history"
URL = "https://www.scstrade.com/MarketStatistics/MS_HistoricalPrices.aspx/chart"
DAY = 86400


def download(n_symbols=90, since="2022-01-01"):
    CACHE.mkdir(parents=True, exist_ok=True)
    q = fetch_quotes()
    uni = load_universe(ROOT / "data" / "shariah_universe.json")
    compliant = {s for s, v in uni["stocks"].items() if v.get("compliant")}
    cand = [x for x in q if x.symbol in compliant and x.current and x.volume]
    cand.sort(key=lambda x: (x.current or 0) * (x.volume or 0), reverse=True)
    syms = [x.symbol for x in cand[:n_symbols]]
    s = make_session()
    s.headers.update({"Content-Type": "application/json; charset=utf-8",
                      "X-Requested-With": "XMLHttpRequest",
                      "Referer": "https://www.scstrade.com/MarketStatistics/MS_HistoricalPrices.aspx"})
    for sym in syms:
        fp = CACHE / f"{sym}.json"
        if fp.exists() and fp.stat().st_size > 500:
            continue
        try:
            r = s.post(URL, data=json.dumps({"par": sym, "date1": since,
                                             "date2": "2026-12-31"}), timeout=30)
            out = []
            for d in r.json().get("d", []):
                m = re.search(r"\((\d+)", d["trading_Date"])
                if m:
                    out.append({"date": int(m.group(1)) // 1000,
                                "close": float(d["trading_close"]),
                                "vol": float(d["trading_vol"])})
            if len(out) >= 100:
                out.sort(key=lambda z: z["date"])
                fp.write_text(json.dumps(out))
        except Exception as e:  # noqa: BLE001
            print(f"  {sym}: {e}")
        time.sleep(0.15)


def load():
    series = {}
    for fp in CACHE.glob("*.json"):
        rows = json.loads(fp.read_text())
        if len(rows) >= 252:
            series[fp.stem] = rows
    return series


def asof(rows, t):
    lo, hi = 0, len(rows)
    while lo < hi:
        mid = (lo + hi) // 2
        if rows[mid]["date"] <= t: lo = mid + 1
        else: hi = mid
    return rows[:lo]


def pctile(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.5] * len(vals)
    if len(vals) > 1:
        for rank, i in enumerate(order):
            r[i] = rank / (len(vals) - 1)
    return r


def score_at(series, t):
    trend, mom, liq, syms, prices = [], [], [], [], []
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
        if not s6:
            continue
        avgval = st.mean([r["close"] * r["vol"] for r in s[-60:]])
        if avgval < 1_000_000:
            continue
        trend.append(price / sma - 1); mom.append(price / s6[-1]["close"] - 1)
        liq.append(avgval); syms.append(sym); prices.append(price)
    if len(syms) < 10:
        return []
    pt, pm, pl = pctile(trend), pctile(mom), pctile(liq)
    out = [(syms[i], 0.5 * pt[i] + 0.25 * pm[i] + 0.25 * pl[i], prices[i])
           for i in range(len(syms))]
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def fwd(series, sym, t0, t1):
    s0, s1 = asof(series[sym], t0), asof(series[sym], t1)
    return (s1[-1]["close"] / s0[-1]["close"] - 1) if (s0 and s1) else None


def main():
    print("Downloading / loading history (cached in data/history/) ...")
    download()
    series = load()
    print(f"loaded {len(series)} symbols with >=1y history")
    dates = sorted({r["date"] for rows in series.values() for r in rows})
    end = dates[-1]
    rebal, seen = [], set()
    for d in dates:
        dt = datetime.fromtimestamp(d, tz=timezone.utc)
        if dt.year < 2023:
            continue
        if (dt.year, dt.month) not in seen:
            seen.add((dt.year, dt.month)); rebal.append(d)

    cagr = lambda eq, m: eq ** (12 / m) - 1
    def maxdd(c):
        peak = dd = c[0] and 0.0
        peak = c[0]
        for v in c:
            peak = max(peak, v); dd = min(dd, v / peak - 1)
        return dd

    def run(N):
        eq_s = eq_b = 1.0; wins = 0; curve = []; prets = brets = None
        prets, brets = [], []
        for k in range(len(rebal) - 1):
            ranked = score_at(series, rebal[k])
            if not ranked:
                continue
            pr = [x for x in (fwd(series, s, rebal[k], rebal[k + 1])
                              for s, _, _ in ranked[:N]) if x is not None]
            allr = [x for x in (fwd(series, s, rebal[k], rebal[k + 1])
                                for s, _, _ in ranked) if x is not None]
            if not pr or not allr:
                continue
            sp, sb = st.mean(pr), st.mean(allr)
            eq_s *= 1 + sp; eq_b *= 1 + sb; wins += sp >= sb
            prets += pr; brets += allr; curve.append(eq_s)
        n = len(curve)
        return dict(n=n, ret=eq_s - 1, mkt=eq_b - 1, cagr=cagr(eq_s, n),
                    beat=wins / n, hit=sum(x > 0 for x in prets) / len(prets),
                    base=sum(x > 0 for x in brets) / len(brets),
                    dd=maxdd([1.0] + curve))

    print("\n=== BACKTEST 2023-01 .. 2026-12 (PRICE SIGNALS ONLY; no fundamentals) ===")
    print(f"{'picks':>5}{'strat ret':>11}{'CAGR':>7}{'mkt ret':>9}"
          f"{'beat mkt':>9}{'monthly hit':>13}{'maxDD':>8}")
    for N in (1, 2, 5, 10):
        r = run(N)
        print(f"{N:>5}{r['ret']:>+11.0%}{r['cagr']:>+7.0%}{r['mkt']:>+9.0%}"
              f"{r['beat']:>9.0%}{r['hit']:>12.0%}{r['dd']:>8.0%}")
    print(f"(market = equal-weight all {len(series)} names; monthly base-rate up "
          f"= {run(2)['base']:.0%})")

    print("\n=== longer-horizon UP-rate: top-2 picks vs ALL names (base rate) ===")
    for H, lbl in [(182, "6-month"), (365, "12-month")]:
        ph = pt = bh = bt = 0
        for t0 in rebal:
            if t0 + H * DAY > end:
                break
            ranked = score_at(series, t0)
            for j, (sym, _, _) in enumerate(ranked):
                r = fwd(series, sym, t0, t0 + H * DAY)
                if r is None:
                    continue
                bt += 1; bh += r > 0
                if j < 2:
                    pt += 1; ph += r > 0
        if pt and bt:
            print(f"{lbl}: picks up {ph/pt:.0%} (n={pt}) vs all up {bh/bt:.0%} "
                  f"-> edge {(ph/pt - bh/bt)*100:+.0f} pts")
    print("\nReminder: monthly hit-rate near 50-55% is normal and expected. "
          "No honest system predicts single stocks at 90%.")


if __name__ == "__main__":
    main()
