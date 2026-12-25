# Your first trade — step by step

A beginner's walkthrough: from the daily recommendation → placing the order in
KTrade → recording it so your profit/loss tracking goes live. Take your time; you
only do the "first time" setup once.

---

## Before you start (one-time)

1. **KTrade account approved & funded.** You applied for a **Sahulat** account.
   Once approved, log in to the KTrade app and **deposit money** (bank
   transfer / Raast). Wait until the cash shows as *available/cleared* — you can
   only buy with cleared funds.
2. **Start small.** For your very first trade, buy just **one** of the day's
   recommended names with a small amount. The goal is to learn the mechanics,
   not to deploy everything.

---

## Step 1 — Read today's recommendation

Open your dashboard: **https://muhammadammar33.github.io/psx-daily-advisor/**
(or your morning email). The top card, **"This month — deploy Rs 7,500"**, tells
you exactly:

> **OGDC** — BUY 13 @ Rs 279.12 = Rs 3,629
> *P/E 4.6 (cheap); dividend yield 6.6%; highly liquid*

That means: symbol **OGDC**, about **13 shares**, around **Rs 279** each. The
share count is a guide for your budget — buying 10 or 12 instead is totally fine.

---

## Step 2 — Place the order in KTrade

Labels may differ slightly as the app updates, but the flow is:

1. Open the **KTrade** app → log in.
2. **Search** the symbol (e.g. `OGDC`) and open it.
3. Tap **Buy**.
4. **Quantity:** the number of shares (e.g. `13`). PSX trades whole shares only.
5. **Order type / price — use a LIMIT order, not Market:**
   - Set the **limit price** at or just slightly above the current price
     (e.g. current Rs 279 → limit `280`). This caps what you pay and protects you
     on less-liquid stocks. A *market* order can fill at a worse price.
6. **Validity:** "Day" is fine (the order expires if unfilled by close).
7. **Review** the order — check symbol, quantity, price — then **confirm**
   (you'll enter your PIN).
8. Watch the order status change to **Executed/Filled**. If it stays *Pending*,
   your limit was below the market — nudge it up a little and resubmit.

> **Charges:** a small brokerage fee + taxes apply (roughly a fraction of a
> percent). So your real cost per share is a touch above the screen price —
> that's normal. Settlement is **T+2** (shares/cash settle 2 working days later),
> but they show in your portfolio right away.

---

## Step 3 — Record the trade (so P&L tracking works)

Your system only knows what you own if you tell it.

**Easiest — use the dashboard form.** On your dashboard, the **"Update your
portfolio"** card lets you add rows (or click **"+ Add today's picks"**), then
**Download portfolio.json** (or **Copy JSON**) and commit it — no hand-typed JSON.
It runs entirely in your browser; nothing is sent anywhere.

**Or edit the file by hand** — **`data/portfolio.json`** in your GitHub repo:

1. Go to your repo → open **`data/portfolio.json`** → click the **pencil (Edit)**.
2. Add your holding under `holdings`. Using the example (13 OGDC filled at an
   average of Rs 279.50 including the small fees):

```json
{
  "cash_pkr": 0,
  "holdings": {
    "OGDC": { "shares": 13, "avg_cost": 279.50 }
  }
}
```

- **shares** = how many you actually got filled.
- **avg_cost** = what you paid per share. For accuracy, use
  **(total rupees you paid, including fees) ÷ shares**. If that's fiddly, just use
  your fill price — P&L will be off only by the tiny fee.

3. Scroll down → **Commit changes** (a short message like "Bought 13 OGDC").
4. On the next daily run your dashboard's **"Your portfolio — profit/loss"** card
   and the performance chart light up with real numbers.

---

## Step 4 — Each month after

- When you buy a **new** name, add another line under `holdings` the same way.
- When you **top up** a name you already own, update its `shares` and recompute
  `avg_cost` as a weighted average:

  ```
  new avg_cost = (old_shares × old_avg_cost + new_shares × new_price) ÷ total_shares
  ```

  *Example:* own 13 @ 279.50, buy 5 more @ 290 →
  `(13×279.50 + 5×290) ÷ 18 = 282.4`, shares `18`.

- If the dashboard ever flags a holding **SELL** (e.g. it left the Shariah list)
  or **TRIM**, act on it, then update `portfolio.json` to match.

---

## Golden rules for a beginner

1. **Only money you won't need for years.** This is long-term investing.
2. **Limit orders, not market orders.**
3. **Don't panic-sell dips.** The backtest showed ~−29% dips are normal on the
   way to long-term gains; selling in fear is how people lose.
4. **Keep contributing every month** — steady accumulation is the whole edge.
5. This system is **decision support, not advice or a guarantee.** The final
   decision — and the money — are yours. Verify figures before you trade.
