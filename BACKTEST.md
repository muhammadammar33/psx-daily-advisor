# Backtest results (and the truth about "accuracy")

**Run it yourself:** `python scripts/backtest.py` (downloads ~5y of daily PSX
history from scstrade.com, caches it in `data/history/`, runs a walk-forward test).

## The headline: 90% accuracy is not achievable — by anyone

Tested on real PSX history, **Jan 2023 → Dec 2026**, 83 liquid Shariah-compliant
names, rebalanced monthly with **no look-ahead** (each month uses only data
available up to that date):

| Metric | Result | What it means |
|---|---|---|
| **Monthly hit-rate** (pick up over the month) | **52–56%** | Barely above a coin flip — and the market's own base rate was 54%. This is normal; it's true for professionals too. |
| **6-month up-rate** (top-2 picks) | **73%** (vs 65% for all stocks) | A **real but modest** edge: +8 points over just buying everything. |
| **12-month up-rate** (top-2 picks) | **74%** (vs 74% for all stocks) | +1 point — i.e. almost entirely the bull market, not skill. |

So the honest "accuracy" is roughly **55% monthly** and **~65–75% over 6–12
months**, and most of the longer-horizon number is simply that PSX rose. **There
is no 55%→90% dial to turn.** Any product claiming 90% on single stocks is
overfit (fails on real money) or dishonest.

## What else the backtest taught us (and how the system already responds)

| Finding | Design response |
|---|---|
| Concentrating in 1–2 names gave brutal drawdowns (**−52% to −69%**). | The system uses **DCA** — 1–2 buys/month that **accumulate into many names over time**, which the test shows cuts drawdown to ~−30%. |
| In this bull run the simple equal-weight market (+276%) beat the price-momentum picks. | The live edge is meant to come from the **value + dividend tilt (60% of the score)**, not momentum. |
| Diversification (5–10 names) kept most of the return with far less risk. | Caps per stock/sector + steady accumulation push toward this naturally. |

## Honest limitations of this backtest

- **Only price signals tested** (trend/momentum/liquidity ≈ 40% of the live
  score). The **value/income tilt (60%) is NOT validated** — backtesting it needs
  point-in-time fundamentals we don't have.
- **Survivorship bias:** the universe is *today's* listed names, so companies
  that delisted or collapsed are missing — this flatters every number above.
- **Shariah status is today's**, not point-in-time.
- One market regime (a strong bull market); a bear market would look very different.

## DCA simulation — your *actual* strategy (run `scripts/backtest_strategy.py`)

Simulating what you'll really do — invest **Rs 7,500/month, buy the top-2, keep
them, never sell** — over the same 48 months (Rs 360,000 invested total):

| Strategy | Final value | Return on invested | Worst dip | # names held |
|---|---|---|---|---|
| Momentum only | Rs 593k | +65% | −32% | 24 |
| Contrarian/value only | Rs 449k | +25% | −29% | 17 |
| **Value + trend blend** | **Rs 630k** | **+75%** | **−29%** | 29 |
| Whole market (all names) | Rs 645k | +79% | −29% | 83 |

**Two big, reassuring findings:**
1. **DCA removes the scary drawdown.** The −69% dip earlier was *concentrated
   lump-sum* in 2 names. Your real monthly accumulation spreads into ~29 names and
   the worst dip falls to **~−29%** — the single most important risk result here.
2. **The value+trend blend (what the live model does) was the best active
   strategy** — +75% with the lowest dip, and the best 6-month up-rate below.

### Factor direction (6-month forward up-rate)
| Tilt | Up-rate |
|---|---|
| Momentum | 73% |
| Contrarian/value | 66% |
| **Blend (value + trend)** | **77%** (vs ~65% market base) |

Blending value with trend beat either alone — confirming the live model's design
direction is sound. (It still couldn't beat simply owning *everything* in this
exceptional bull market — the lesson is **diversify widely**, which DCA does.)

### How many buys per month? (why `picks_per_month: 2`)

Same DCA sim, varying how many names you split each month's Rs 7,500 across:

| Buys/month | Final value | Return | Worst dip | # names | Cash actually deployed |
|---|---|---|---|---|---|
| 1 | Rs 617k | +71% | −31% | 20 | 96% |
| **2** | **Rs 630k** | **+75%** | **−29%** | 29 | **95%** |
| 3 | Rs 610k | +70% | −28% | 34 | 93% |
| 4 | Rs 585k | +63% | −28% | 39 | 91% |

**2 wins.** Splitting into 3–4 only shaves the drawdown by ~1 point but **lowers
return and wastes more cash** to whole-share rounding (a Rs 2,500 slice can't buy
a sensible lot of a Rs 1,260 share). So the system stays at 2 — revisit only if
your monthly contribution grows a lot.

## Point-in-time fundamentals — why not yet, and the fix

The true P/E + dividend-yield tilt (60% of the live score) **can't be backtested
on the past**: historical point-in-time fundamentals aren't freely available for
PSX (scstrade and Sarmaaya serve them via JS APIs with no clean endpoint; PSX's
own portal is blocked from CI). Rather than fake it, the system now **archives a
dated fundamentals snapshot every run** (`data/fundamentals_snapshots/`). After a
few months of real snapshots we can backtest the exact value/income tilt honestly.

## The takeaway for how to use this system

It is **decision support for long-term, diversified, Shariah-compliant
accumulation** — buy cheap, dividend-paying companies a little each month and
hold for years. It is **not** a short-term oracle. Judge it over years on
**total return vs KSE100/KMI30 and risk**, not on day-to-day "was it right."
