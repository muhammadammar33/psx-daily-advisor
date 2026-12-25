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
  4. Score them (trend, momentum, liquidity; value & dividends coming in v1.1)
  5. Size this month's Rs. 5,000–10,000 across the top 1–2, within your caps
  6. Flag any holding to SELL / TRIM / REVIEW
  7. Email you + update your dashboard
```

The **Shariah-compliant list** is refreshed **weekly** (it changes rarely) and
cached in `data/shariah_universe.json`.

## Your settings — `config.yaml`

Everything you control lives in `config.yaml`: monthly contribution, max % per
stock, max % per sector, liquidity floor, how many picks per month, sectors or
symbols to exclude. Edit it on GitHub and commit — the next run uses it.

## Your holdings — `data/portfolio.json`

After you actually buy or sell, update this file so the advisor knows what you
own (and can tell you what to trim or exit):

```json
{ "cash_pkr": 0, "holdings": { "MEBL": { "shares": 10, "avg_cost": 530 } } }
```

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

3. **Run it once now:** Repo → **Actions → “Daily PSX advisor” → Run workflow.**
   Then open the dashboard.

## Run locally

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m psx.run_daily          # daily report
python scripts/build_shariah_universe.py        # refresh Shariah list
```

## Roadmap

- **v1 (now):** full pipeline — prices, Shariah filter, trend/momentum/liquidity
  scoring, DCA sizing, email + dashboard, daily buy/trim/sell actions.
- **v1.1:** fundamentals (dividend yield, P/E, EPS, earnings quality) folded into
  the score, via `dps.psx.com.pk` / rendered sources — makes long-term picks
  genuinely fundamentals-driven.
- **v1.2:** backtesting on accumulated history; performance tracking of past calls.

## Layout

```
config.yaml                  your settings
data/snapshots/              daily price snapshots (history)
data/shariah_universe.json   cached Shariah-compliant list (weekly)
data/portfolio.json          your holdings
data/latest.json             machine-readable latest recommendation
docs/index.html              your dashboard (GitHub Pages)
src/psx/                      the engine (fetch, score, recommend, report)
scripts/                      batch jobs
.github/workflows/           the daily & weekly automation
```
