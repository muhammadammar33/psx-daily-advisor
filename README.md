# PSX Daily Advisor

A free, automated, **Shariah-compliant, long-term** investment assistant for the
Pakistan Stock Exchange. Every weekday morning it screens **every** listed PSX
company, scores the Shariah-compliant ones, and tells you — with reasons — which
1–2 to put this month's money into, how many shares, the rupee amount, and
whether to trim or exit anything you hold.

> ⚠️ **This is decision-support, not investment advice, and not a guarantee of
> profit.** It applies transparent, disciplined rules so you invest
> systematically instead of emotionally. Markets carry real risk — you can lose
> money. Always verify the numbers and make your own decision before you trade.

---

## How it works

```
Every weekday 08:30 AM PKT (GitHub Actions, free)
  1. Fetch all ~527 PSX companies (price, volume) from www.psx.com.pk
  2. Save a daily snapshot  → data/snapshots/  (your price history grows for free)
  3. Keep only Shariah-compliant + liquid + sensibly-priced companies
  4. Score them (value/P-E, dividend yield, trend, momentum, liquidity)
  5. Read the market: regime (breadth + index trend), strong/weak sectors, news
  6. Size this month's Rs. 5,000–10,000 across the top 1–2, within your caps
  7. Flag any holding to SELL / TRIM / REVIEW
  8. Email you + update your dashboard
```

The **research layer** adds market context around the picks: a **market regime**
(risk-on / neutral / risk-off, from market breadth and the index trend) that
suggests whether to deploy fully or hold some cash back, the **strongest and
weakest sectors** today, and the **latest Pakistan market-news headlines**
(Business Recorder). News is shown as general context — it is not keyword-matched
to individual companies, because many PSX names are common words and that would
mislead. Precise per-company news + sentiment is the optional LLM add-on below.

The **Shariah-compliant list** is refreshed **weekly** (it changes rarely) and
cached in `data/shariah_universe.json`.

## Your settings — `config.yaml`

Everything you control lives in `config.yaml`: monthly contribution, max % per
stock, max % per sector, liquidity floor, how many picks per month, sectors or
symbols to exclude. Edit it on GitHub and commit — the next run uses it.

## First trade walkthrough

New to this? **[FIRST_TRADE.md](FIRST_TRADE.md)** walks you from the daily pick → placing the KTrade order → recording it for profit/loss tracking.

## Your holdings & profit tracking — `data/portfolio.json`

After you actually buy or sell, update this file so the advisor knows what you
own. Include `avg_cost` (your average buy price) and it will show your
**profit/loss** — per holding and overall — on the dashboard and in the email:

```json
{ "cash_pkr": 0, "holdings": { "MEBL": { "shares": 10, "avg_cost": 530 } } }
```

Every run also appends your portfolio's total value to
`data/portfolio_history.csv`, so your performance over time is recorded (and
charts can be built from it later).

## One-time setup (≈5 minutes)

1. **Enable the dashboard (GitHub Pages):**
   Repo → **Settings → Pages** → *Build and deployment* → Source:
   **Deploy from a branch**, Branch: **main**, Folder: **/docs** → Save.
   Your dashboard will be at `https://<your-username>.github.io/psx-daily-advisor/`.

2. **Turn on email (optional but recommended):**
   Repo → **Settings → Secrets and variables → Actions → New repository secret**,
   add:
   - `EMAIL_TO` — the address to receive the report (e.g. your Gmail)
   - `SMTP_USER` — the Gmail address that sends it
   - `SMTP_PASSWORD` — a Gmail **App Password**
     (Google Account → Security → 2-Step Verification → App passwords)
   (Leave these out and email is simply skipped; the dashboard still updates.)

   **Optional — news sentiment (costs a little):** add `LLM_API_KEY` (an
   Anthropic API key) to also score the day's news tone (−1…+1) and show it in
   the report. Optional overrides: `LLM_MODEL` (default `claude-haiku-5-5`),
   `LLM_API_URL`. Without the key, headlines still show; only the tone score is
   skipped.

3. **Run it once now:** Repo → **Actions → “Daily PSX advisor” → Run workflow.**
   Then open the dashboard.

## Run locally

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m psx.run_daily          # daily report
python scripts/build_shariah_universe.py        # refresh Shariah list
```

## Roadmap

- **v1:** full pipeline — prices, Shariah filter, trend/momentum/liquidity
  scoring, DCA sizing, email + dashboard, daily buy/trim/sell actions. ✅
- **v1.1:** fundamentals (dividend yield, P/E, EPS, P/B) folded into the
  score so long-term picks are value- and income-driven; plus **portfolio
  profit/loss tracking** and a daily performance log. ✅
- **v1.2:** a performance chart on the dashboard (value vs. invested). ✅
- **v1.3 (now):** research layer — market regime (breadth + index trend),
  sector strength, and latest Pakistan market news on the dashboard & email;
  optional LLM news-sentiment score. ✅
- **backtest:** see [BACKTEST.md](BACKTEST.md) — real walk-forward test; honest ~55% monthly / ~73% 6-month hit-rate (no 90% exists)
- **next:** point-in-time fundamentals backtest; better sector coverage;
  per-company news/sentiment via the LLM layer.

## Layout

```
config.yaml                  your settings
data/snapshots/              daily price snapshots (history)
data/shariah_universe.json   cached Shariah-compliant list (weekly)
data/fundamentals.json       cached dividend yield / P/E / EPS / P/B (weekly)
data/portfolio.json          your holdings (+ avg_cost for profit/loss)
data/portfolio_history.csv   your portfolio value logged over time
data/market_history.csv      market breadth & proxy-index level over time
data/latest.json             machine-readable latest recommendation
docs/index.html              your dashboard (GitHub Pages)
src/psx/                      the engine (fetch, score, recommend, research, news, report)
scripts/build_shariah_universe.py   weekly: compliance (Python)
scripts/build_fundamentals.js       weekly: fundamentals (Node + Playwright)
.github/workflows/           the daily & weekly automation
```
