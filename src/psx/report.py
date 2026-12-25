"""Render the daily output: a JSON payload, a static HTML dashboard
(docs/index.html, served by GitHub Pages) and an HTML email body.
"""
from __future__ import annotations

import json
import html
from pathlib import Path
from datetime import datetime, timezone

from .chart import render_performance_svg

DISCLAIMER = (
    "Rules-based decision support for your own research — NOT investment advice "
    "and NOT a guarantee of profit. Markets carry risk; you can lose money. "
    "Verify every figure and make your own decision before trading."
)


def _esc(x) -> str:
    return html.escape(str(x))


def _fmt(n, nd=2):
    if n is None:
        return "—"
    return f"{n:,.{nd}f}"


def write_payload(rec: dict, meta: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"meta": meta, "recommendation": rec}, indent=2))
    return path


# ─────────────────────────── HTML dashboard ────────────────────────────────
_CSS = """
:root{color-scheme:light dark;--bg:#0f1115;--card:#1a1d24;--fg:#e8eaed;
--muted:#9aa0a6;--line:#2a2e37;--green:#2fbf71;--amber:#f5a623;--red:#e5534b;
--accent:#4c9aff}
@media(prefers-color-scheme:light){:root{--bg:#f6f7f9;--card:#fff;--fg:#1a1d24;
--muted:#5f6368;--line:#e3e6ea}}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 -apple-system,Segoe UI,Roboto,
Helvetica,Arial,sans-serif;background:var(--bg);color:var(--fg)}
.wrap{max-width:860px;margin:0 auto;padding:20px}
h1{font-size:22px;margin:0 0 2px}.sub{color:var(--muted);font-size:13px;margin-bottom:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
padding:16px 18px;margin:14px 0}
.card h2{font-size:15px;text-transform:uppercase;letter-spacing:.04em;
color:var(--muted);margin:0 0 12px}
.buy{border-left:4px solid var(--green)}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:10px;
padding:10px 0;border-top:1px solid var(--line)}.row:first-of-type{border-top:0}
.sym{font-weight:700;font-size:17px}.name{color:var(--muted);font-size:13px}
.big{font-size:17px;font-weight:700}.reasons{color:var(--muted);font-size:13px;margin-top:4px}
.pill{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px}
.p-buy{background:rgba(47,191,113,.15);color:var(--green)}
.p-sell{background:rgba(229,83,75,.15);color:var(--red)}
.p-trim,.p-review{background:rgba(245,166,35,.15);color:var(--amber)}
.p-hold{background:rgba(154,160,166,.15);color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:8px 6px;border-top:1px solid var(--line)}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase}
td.r,th.r{text-align:right}
.score{font-weight:700}
.pos{color:var(--green);font-weight:700}.neg{color:var(--red);font-weight:700}
.hero{font-size:26px;font-weight:800;margin:0 0 10px}
.hero .name{font-size:13px;font-weight:400}
.row2{padding:3px 0;font-size:14px}
ul.news{margin:4px 0;padding-left:18px}ul.news li{margin:5px 0;font-size:14px}
ul.news a{color:var(--accent);text-decoration:none}ul.news a:hover{text-decoration:underline}
.disc{color:var(--muted);font-size:12px;margin-top:20px;line-height:1.5}
.empty{color:var(--muted);font-style:italic}
"""


def _buy_rows(buys):
    if not buys:
        return '<div class="empty">No buy that clears the rules today. ' \
               'Hold your cash — a forced trade is worse than a skipped month.</div>'
    out = []
    for b in buys:
        reasons = "; ".join(_esc(r) for r in b["reasons"]) or "top-ranked eligible name"
        out.append(f"""
        <div class="row">
          <div><span class="sym">{_esc(b['symbol'])}</span>
            <span class="pill p-buy">BUY {b['shares']}</span>
            <div class="name">{_esc(b['name'])} · {_esc(b.get('sector') or '')}</div>
            <div class="reasons">{reasons}</div></div>
          <div style="text-align:right">
            <div class="big">Rs {_fmt(b['amount'],0)}</div>
            <div class="name">{b['shares']} × Rs {_fmt(b['price'])}</div></div>
        </div>""")
    return "".join(out)


def _review_rows(reviews):
    actionable = [r for r in reviews if r["action"] != "HOLD"]
    if not actionable:
        return '<div class="empty">Nothing to sell or trim — all holdings within plan.</div>'
    out = []
    for r in actionable:
        cls = {"SELL": "p-sell", "TRIM": "p-trim", "REVIEW": "p-review"}.get(r["action"], "p-hold")
        out.append(f"""
        <div class="row">
          <div><span class="sym">{_esc(r['symbol'])}</span>
            <span class="pill {cls}">{_esc(r['action'])}</span>
            <div class="reasons">{_esc(r['reason'])}</div></div>
          <div style="text-align:right"><div class="name">{r['shares']} sh · Rs {_fmt(r['value'],0)}</div></div>
        </div>""")
    return "".join(out)


def _watch_rows(watch):
    out = []
    for w in watch:
        reasons = "; ".join(_esc(r) for r in (w.get("reasons") or [])[:2])
        out.append(f"""<tr><td><b>{_esc(w['symbol'])}</b><div class="name">{_esc(w.get('sector') or '')}</div></td>
        <td class="score">{_fmt(w['score'],1)}</td><td class="r">Rs {_fmt(w.get('price'))}</td>
        <td class="name">{reasons}</td></tr>""")
    return "".join(out)


def _portfolio_card(pnl: dict) -> str:
    rows = pnl.get("holdings", [])
    if not rows:
        return ('<div class="card"><h2>Your portfolio — profit / loss</h2>'
                '<div class="empty">No holdings tracked yet. After you buy, add them to '
                'data/portfolio.json (shares + avg_cost) and your profit/loss shows here.</div></div>')
    body = []
    for r in rows:
        pnl_v = r.get("pnl")
        pct = r.get("pnl_pct")
        if pnl_v is None:
            tag = '<span class="name">add avg_cost for P&amp;L</span>'
        else:
            cls = "pos" if pnl_v >= 0 else "neg"
            sign = "+" if pnl_v >= 0 else ""
            tag = (f'<span class="{cls}">{sign}Rs {_fmt(pnl_v,0)}'
                   f' ({sign}{_fmt(pct,1)}%)</span>')
        body.append(f"""<tr><td><b>{_esc(r['symbol'])}</b><div class="name">{r['shares']} sh
          @ Rs {_fmt(r.get('avg_cost'))}</div></td>
          <td class="r">Rs {_fmt(r.get('price'))}</td>
          <td class="r">Rs {_fmt(r.get('value'),0)}</td>
          <td class="r">{tag}</td></tr>""")
    tp = pnl.get("total_pnl")
    tr = pnl.get("total_return_pct")
    if tp is None:
        total_line = (f'Market value Rs {_fmt(pnl.get("market_value"),0)} · '
                      f'cash Rs {_fmt(pnl.get("cash_pkr"),0)} · '
                      f'<b>total Rs {_fmt(pnl.get("total_value"),0)}</b>')
    else:
        cls = "pos" if tp >= 0 else "neg"
        sign = "+" if tp >= 0 else ""
        total_line = (f'Invested Rs {_fmt(pnl.get("invested_cost"),0)} → '
                      f'now Rs {_fmt(pnl.get("market_value"),0)} · '
                      f'<b class="{cls}">{sign}Rs {_fmt(tp,0)} ({sign}{_fmt(tr,1)}%)</b> · '
                      f'cash Rs {_fmt(pnl.get("cash_pkr"),0)}')
    return f"""<div class="card"><h2>Your portfolio — profit / loss</h2>
      <table><tr><th>Holding</th><th class="r">Price</th><th class="r">Value</th>
      <th class="r">Unrealised P&amp;L</th></tr>{''.join(body)}</table>
      <div class="name" style="margin-top:10px">{total_line}</div></div>"""


def _performance_card(rec: dict, history: list[dict] | None) -> str:
    pnl = rec.get("pnl", {})
    chart = render_performance_svg(history or [])
    hero = ""
    if pnl.get("holdings") and pnl.get("total_value") is not None:
        tp = pnl.get("total_pnl")
        if tp is None:
            hero = f'<div class="hero">Rs {_fmt(pnl["total_value"],0)}<span class="name"> total value</span></div>'
        else:
            cls = "pos" if tp >= 0 else "neg"
            sign = "+" if tp >= 0 else ""
            hero = (f'<div class="hero">Rs {_fmt(pnl["total_value"],0)}'
                    f'<span class="{cls}" style="font-size:16px"> {sign}{_fmt(pnl.get("total_return_pct"),1)}%</span>'
                    f'<span class="name"> total value · {sign}Rs {_fmt(tp,0)} all-time</span></div>')
    return f'<div class="card"><h2>Performance</h2>{hero}{chart}</div>'


def _market_card(research: dict) -> str:
    if not research:
        return ""
    reg = research.get("regime", {})
    br = research.get("breadth", {})
    label = reg.get("label", "neutral")
    cls = {"risk-on": "pos", "risk-off": "neg"}.get(label, "")
    sectors = research.get("sectors", {})
    strong = ", ".join(f'{s["sector"].title()} ({s["avg_change_pct"]:+.1f}%)'
                       for s in sectors.get("strongest", [])[:3]) or "—"
    weak = ", ".join(f'{s["sector"].title()} ({s["avg_change_pct"]:+.1f}%)'
                     for s in sectors.get("weakest", [])[:3]) or "—"
    sent = research.get("sentiment_avg")
    sent_line = (f'<div class="row2"><b>News tone</b> '
                 f'<span class="{"pos" if sent>=0 else "neg"}">{sent:+.2f}</span> '
                 f'(−1 to +1)</div>') if sent is not None else ""
    return f"""<div class="card"><h2>Market context</h2>
      <div class="row2"><b>Market regime</b> <span class="pill {('p-buy' if cls=='pos' else 'p-sell' if cls=='neg' else 'p-hold')}">{_esc(label.upper())}</span>
        &nbsp;· {br.get('pct_positive','?')}% of stocks up today</div>
      <div class="reasons" style="margin:4px 0 10px">{_esc(reg.get('note',''))}</div>
      <div class="row2"><b>Strongest sectors</b> <span class="name">{_esc(strong)}</span></div>
      <div class="row2"><b>Weakest sectors</b> <span class="name">{_esc(weak)}</span></div>
      {sent_line}</div>"""


def _news_card(research: dict) -> str:
    items = (research or {}).get("news", [])
    if not items:
        return ""
    rows = "".join(
        f'<li><a href="{_esc(h["url"])}" target="_blank" rel="noopener">{_esc(h["title"])}</a></li>'
        for h in items)
    return f"""<div class="card"><h2>Latest market news</h2>
      <ul class="news">{rows}</ul>
      <div class="reasons">Pakistan business &amp; market headlines (Business Recorder).
      General context — not company-specific advice.</div></div>"""


def render_dashboard_html(rec: dict, meta: dict, history: list[dict] | None = None) -> str:
    cash = rec.get("cash_left_after_buys", 0)
    cash_note = (f'<div class="name" style="margin-top:8px">Cash left over after buys: '
                 f'Rs {_fmt(cash,0)} (carry to next month)</div>') if rec.get("buys") else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(meta.get('title','PSX Daily Advisor'))}</title><style>{_CSS}</style></head>
<body><div class="wrap">
  <h1>{_esc(meta.get('title','PSX Daily Advisor'))}</h1>
  <div class="sub">Shariah-compliant · long-term · updated {_esc(meta.get('generated'))} ·
   {meta.get('eligible_count','?')} eligible of {meta.get('universe_count','?')} companies ·
   price history: {meta.get('history_sessions','?')} sessions</div>

  <div class="card buy"><h2>This month — deploy Rs {_fmt(rec.get('monthly_contribution'),0)}</h2>
    {_buy_rows(rec.get('buys', []))}{cash_note}</div>

  {_market_card(rec.get('research', {}))}

  {_portfolio_card(rec.get('pnl', {}))}

  {_performance_card(rec, history)}

  <div class="card"><h2>Your holdings — action needed</h2>{_review_rows(rec.get('reviews', []))}</div>

  <div class="card"><h2>Top watchlist (highest-scoring eligible)</h2>
    <table><tr><th>Company</th><th>Score</th><th class="r">Price</th><th>Why</th></tr>
    {_watch_rows(rec.get('top_watchlist', []))}</table></div>

  {_news_card(rec.get('research', {}))}

  <div class="disc">⚠️ {_esc(DISCLAIMER)}</div>
</div></body></html>"""


def render_email_html(rec: dict, meta: dict) -> str:
    def line(label, body):
        return f'<p style="margin:6px 0"><b>{label}</b> {body}</p>'
    buys = rec.get("buys", [])
    if buys:
        buy_html = "".join(
            f'<li><b>BUY {b["shares"]} × {_esc(b["symbol"])}</b> '
            f'@ Rs {_fmt(b["price"])} = <b>Rs {_fmt(b["amount"],0)}</b><br>'
            f'<span style="color:#666;font-size:13px">{_esc("; ".join(b["reasons"]))}</span></li>'
            for b in buys)
        buy_block = f"<ul>{buy_html}</ul>"
    else:
        buy_block = "<p>No buy clears the rules today — hold your cash this cycle.</p>"
    reviews = [r for r in rec.get("reviews", []) if r["action"] != "HOLD"]
    rev_block = ("".join(f'<li><b>{_esc(r["action"])} {_esc(r["symbol"])}</b> — '
                         f'{_esc(r["reason"])}</li>' for r in reviews)
                 or "<li>Nothing to sell or trim.</li>")
    watch = "".join(f'<li>{_esc(w["symbol"])} ({_fmt(w["score"],1)})</li>'
                    for w in rec.get("top_watchlist", [])[:5])
    pnl = rec.get("pnl", {})
    if pnl.get("holdings"):
        tp = pnl.get("total_pnl")
        if tp is None:
            pnl_line = line("Portfolio:", f"value Rs {_fmt(pnl.get('total_value'),0)} "
                            f"(add avg_cost in portfolio.json to see profit/loss).")
        else:
            sign = "+" if tp >= 0 else ""
            pnl_line = line("Portfolio:", f"invested Rs {_fmt(pnl.get('invested_cost'),0)} → "
                            f"now Rs {_fmt(pnl.get('market_value'),0)} "
                            f"({sign}Rs {_fmt(tp,0)}, {sign}{_fmt(pnl.get('total_return_pct'),1)}%).")
    else:
        pnl_line = ""
    research = rec.get("research", {})
    regime = research.get("regime", {})
    reg_line = (line("Market:", f'{regime.get("label","neutral").upper()} — '
                     f'{research.get("breadth",{}).get("pct_positive","?")}% of stocks up. '
                     f'{_esc(regime.get("note",""))}') if regime else "")
    news_items = research.get("news", [])[:3]
    news_block = ("".join(
        f'<li><a href="{_esc(h["url"])}" style="color:#4c63d2">{_esc(h["title"])}</a></li>'
        for h in news_items)) if news_items else ""
    news_html = (f"<h3>Market news</h3><ul>{news_block}</ul>" if news_block else "")
    return f"""<html><body style="font-family:Arial,sans-serif;color:#1a1d24">
    <h2>PSX Daily Advisor — {_esc(meta.get('generated'))}</h2>
    {line('Plan:', f"deploy Rs {_fmt(rec.get('monthly_contribution'),0)} this month, Shariah-compliant, long-term.")}
    {reg_line}
    {pnl_line}
    <h3>Buy</h3>{buy_block}
    <h3>Your holdings</h3><ul>{rev_block}</ul>
    <h3>Top of the watchlist</h3><ul>{watch}</ul>
    {news_html}
    <p style="color:#888;font-size:12px;margin-top:18px">⚠️ {_esc(DISCLAIMER)}</p>
    </body></html>"""
