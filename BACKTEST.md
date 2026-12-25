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

## The takeaway for how to use this system

It is **decision support for long-term, diversified, Shariah-compliant
accumulation** — buy cheap, dividend-paying companies a little each month and
hold for years. It is **not** a short-term oracle. Judge it over years on
**total return vs KSE100/KMI30 and risk**, not on day-to-day "was it right."
