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
:root{color-scheme:dark;
--bg:#06070b;--bg2:#0c0e14;--card:#0e1017;--card2:#12151d;--fg:#eaedf4;--muted:#7e8699;
--line:#191d28;--line2:#242a38;--green:#2fd98a;--amber:#f5b942;--red:#f2676b;
--accent:#6c8cff;--accent2:#9b7cff;--accentw:rgba(108,140,255,.15);
--shadow:0 1px 2px rgba(0,0,0,.6),0 8px 24px rgba(0,0,0,.25)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
-webkit-font-smoothing:antialiased;
background-image:radial-gradient(900px 480px at 50% -8%,rgba(108,140,255,.08),transparent 70%);
background-attachment:fixed;
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1060px;margin:0 auto;padding:22px 20px 44px}
.topbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:18px}
.brand{display:flex;align-items:center;gap:12px}
.logo{width:40px;height:40px;border-radius:11px;color:#fff;font-weight:800;font-size:19px;
display:flex;align-items:center;justify-content:center;box-shadow:var(--shadow);
background:linear-gradient(135deg,var(--accent),var(--accent2))}
h1{font-size:20px;margin:0;font-weight:800;letter-spacing:-.01em}
.sub{color:var(--muted);font-size:12.5px;margin:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(162px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;box-shadow:var(--shadow)}
.kpi.accent{background:linear-gradient(135deg,var(--accentw),transparent)}
.kpi .k-label{font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:7px;font-weight:600}
.kpi .k-val{font-size:24px;font-weight:800;line-height:1.05;letter-spacing:-.02em}
.kpi .k-sub{font-size:11.5px;color:var(--muted);margin-top:6px}
.tabs{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:12px;
padding:5px;margin-bottom:18px;box-shadow:var(--shadow);overflow-x:auto}
.tab{flex:1;min-width:max-content;border:0;background:none;color:var(--muted);font:inherit;
font-weight:600;font-size:13.5px;padding:9px 16px;border-radius:9px;cursor:pointer;white-space:nowrap;transition:.15s}
.tab:hover{color:var(--fg)}
.tab.active{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;
box-shadow:0 2px 14px rgba(108,140,255,.4)}
.panel[hidden]{display:none}
.panel{animation:fade .22s ease}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:0 0 14px;box-shadow:var(--shadow)}
.card:last-child{margin-bottom:0}
.card h2{font-size:12.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:0 0 12px;font-weight:700}
.buy{border-left:4px solid var(--green)}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:10px;
padding:11px 0;border-top:1px solid var(--line)}.row:first-of-type{border-top:0}
.sym{font-weight:700;font-size:16px}.name{color:var(--muted);font-size:12.5px}
.big{font-size:16px;font-weight:700}.reasons{color:var(--muted);font-size:12.5px;margin-top:4px}
.pill{display:inline-block;font-size:10.5px;font-weight:700;padding:2px 8px;border-radius:999px;vertical-align:middle}
.p-buy{background:rgba(52,211,153,.16);color:var(--green)}
.p-sell{background:rgba(242,109,109,.16);color:var(--red)}
.p-trim,.p-review{background:rgba(245,185,66,.16);color:var(--amber)}
.p-hold{background:rgba(154,164,178,.16);color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:9px 6px;border-top:1px solid var(--line)}
th{color:var(--muted);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.03em}
td.r,th.r{text-align:right}
.score{font-weight:700}
.pos{color:var(--green);font-weight:700}.neg{color:var(--red);font-weight:700}
.warnbadge{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:999px;
font-size:10.5px;font-weight:700;letter-spacing:.02em;vertical-align:middle;
color:var(--amber);background:rgba(245,185,66,.13);border:1px solid rgba(245,185,66,.3)}
.hero{font-size:26px;font-weight:800;margin:0 0 10px;letter-spacing:-.02em}
.hero .name{font-size:13px;font-weight:400}
.row2{padding:3px 0;font-size:13.5px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
.grid .card{margin:0}
.span2{grid-column:1 / -1}
@media(max-width:760px){.grid{grid-template-columns:1fr}}
.pf-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.pf-cash{font-size:13.5px;color:var(--muted);margin-left:auto}
.pf-totals{font-size:14px;color:var(--muted);margin:10px 0 2px}
.pfbtn{background:var(--bg2);border:1px solid var(--line);color:var(--fg);
padding:8px 13px;border-radius:9px;font-size:13px;cursor:pointer;text-decoration:none;display:inline-block}
.pfbtn:hover{border-color:var(--accent)}
.pfbtn.primary{background:linear-gradient(135deg,var(--accent),var(--accent2));
border-color:transparent;color:#fff;font-weight:600;box-shadow:0 2px 12px rgba(108,140,255,.35)}
.pfbtn.link{color:var(--accent)}
.pfx{background:none;border:none;color:var(--red);cursor:pointer;font-size:14px}
.pf-json{background:var(--bg2);border:1px solid var(--line);border-radius:9px;padding:11px;
font-size:12px;overflow:auto;max-height:150px;color:var(--muted);white-space:pre}
.pf-msg{font-size:13px;color:var(--green)}
#pf-table input{background:var(--bg2);border:1px solid var(--line);color:var(--fg);
border-radius:7px;padding:6px 8px;font-size:13px}
#pf-table input:focus{outline:2px solid var(--accentw);border-color:var(--accent)}
ul.news{margin:4px 0;padding-left:18px}ul.news li{margin:7px 0;font-size:13.5px}
ul.news a{color:var(--accent);text-decoration:none}ul.news a:hover{text-decoration:underline}
.disc{color:var(--muted);font-size:11.5px;margin-top:22px;line-height:1.55}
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
        badge = ('<span class="warnbadge" title="Trailing loss (negative EPS) — '
                 'cheap P/E is not a real value signal; not auto-recommended">'
                 '⚠ loss-making</span>' if w.get("loss_making") else '')
        out.append(f"""<tr><td><b>{_esc(w['symbol'])}</b>{badge}<div class="name">{_esc(w.get('sector') or '')}</div></td>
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
        eps = r.get("eps")
        badge = (f'<span class="warnbadge" title="Latest results show a trailing '
                 f'loss (EPS {eps:+.2f}) — the low P/E is not a real value signal. '
                 f'Watch this holding.">⚠ loss-making</span>'
                 if r.get("loss_making") else '')
        body.append(f"""<tr><td><b>{_esc(r['symbol'])}</b>{badge}<div class="name">{r['shares']} sh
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


_PF_FORM = r"""<div class="card" id="pf-editor"><h2>Update your portfolio</h2>
  <p class="reasons">Enter what you own, then <b>Download</b> the file and commit it
  to <code>data/portfolio.json</code> in your repo (or Copy &amp; paste). Your
  profit/loss and performance chart update on the next daily run. Nothing is sent
  anywhere — this runs entirely in your browser.</p>
  <table id="pf-table"><thead><tr><th>Symbol</th><th class="r">Shares</th>
    <th class="r">Avg cost (Rs)</th><th class="r">Value now (Rs)</th><th></th></tr></thead>
    <tbody></tbody></table>
  <div id="pf-totals" class="pf-totals"></div>
  <div class="pf-row">
    <button class="pfbtn" onclick="pfAddRow()">+ Add row</button>
    <button class="pfbtn" onclick="pfAddPicks()">+ Add today's picks</button>
    <span class="pf-cash">Cash held (Rs): <input id="pf-cash" type="number"
      min="0" step="1" oninput="pfSync()" style="width:110px"></span>
  </div>
  <pre id="pf-json" class="pf-json"></pre>
  <div class="pf-row">
    <button class="pfbtn primary" onclick="pfDownload()">⬇ Download portfolio.json</button>
    <button class="pfbtn" onclick="pfCopy()">⧉ Copy JSON</button>
    <label class="pfbtn">⬆ Load a file<input type="file" accept=".json,application/json"
      onchange="pfUpload(event)" style="display:none"></label>
    <a id="pf-repo" class="pfbtn link" target="_blank" rel="noopener"></a>
    <span id="pf-msg" class="pf-msg"></span>
  </div>
</div>
<script>
(function(){
  var DATA = __PF_DATA__;
  var rows = (DATA.holdings||[]).map(function(h){return {s:h.symbol,n:h.shares,c:h.avg_cost};});
  if (DATA.cash!=null) document.getElementById("pf-cash").value = DATA.cash;
  var LS = "psx_portfolio_draft";
  try { var saved = JSON.parse(localStorage.getItem(LS)||"null");
        if (saved && saved.rows && saved.rows.length) { rows = saved.rows;
          if (saved.cash!=null) document.getElementById("pf-cash").value = saved.cash; } } catch(e){}
  if (DATA.repo) { var a=document.getElementById("pf-repo");
    a.href="https://github.com/"+DATA.repo+"/edit/main/data/portfolio.json";
    a.textContent="Open repo to paste →"; }
  function esc(v){return String(v==null?"":v);}
  function tbody(){return document.querySelector("#pf-table tbody");}
  function render(){
    var b=tbody(); b.innerHTML="";
    rows.forEach(function(r,i){
      var tr=document.createElement("tr");
      tr.innerHTML='<td><input value="'+esc(r.s)+'" placeholder="OGDC" oninput="pfEdit('+i+',\'s\',this.value)" style="width:90px;text-transform:uppercase"></td>'+
        '<td class="r"><input type="number" min="0" step="1" value="'+esc(r.n)+'" oninput="pfEdit('+i+',\'n\',this.value)" style="width:90px"></td>'+
        '<td class="r"><input type="number" min="0" step="0.01" value="'+esc(r.c)+'" oninput="pfEdit('+i+',\'c\',this.value)" style="width:110px"></td>'+
        '<td class="r big pfval" data-i="'+i+'">—</td>'+
        '<td><button class="pfx" onclick="pfDel('+i+')">✕</button></td>';
      b.appendChild(tr);
    });
    pfSync();
  }
  function build(){
    var h={}; rows.forEach(function(r){
      var sym=(r.s||"").trim().toUpperCase(); var sh=parseInt(r.n,10);
      if(!sym||!sh||sh<=0) return;
      var o={shares:sh}; var c=parseFloat(r.c); if(c>0) o.avg_cost=c; h[sym]=o;
    });
    var cash=parseFloat(document.getElementById("pf-cash").value)||0;
    return {cash_pkr:cash, holdings:h};
  }
  var PRICES = DATA.prices||{};
  function fmt(n){return Math.round(n).toLocaleString("en-PK");}
  window.pfSync=function(){
    document.getElementById("pf-json").textContent=JSON.stringify(build(),null,2);
    // live rupee value per row + running totals
    var mkt=0, invested=0, haveCost=false;
    document.querySelectorAll(".pfval").forEach(function(td){
      var r=rows[+td.dataset.i]; var sym=(r.s||"").trim().toUpperCase();
      var sh=parseInt(r.n,10)||0; var px=PRICES[sym];
      if(px&&sh){ var v=px*sh; td.textContent="Rs "+fmt(v); mkt+=v; }
      else td.textContent="—";
      var c=parseFloat(r.c); if(px&&sh&&c>0){ invested+=c*sh; haveCost=true; }
    });
    var cash=parseFloat(document.getElementById("pf-cash").value)||0;
    var t=document.getElementById("pf-totals");
    var pl = mkt - invested;
    var cls = pl>=0 ? "pos" : "neg";
    var sign = pl>=0 ? "+" : "";
    var plHtml = haveCost ? ' · <b>P/L</b> <span class="'+cls+'">'+sign+"Rs "+fmt(pl)+
       " ("+sign+(invested?((pl/invested*100).toFixed(1)):"0.0")+"%)</span>" : "";
    t.innerHTML = mkt||cash ?
      ('<b>Holdings value</b> Rs '+fmt(mkt)+(cash?' · <b>Cash</b> Rs '+fmt(cash):"")+
       ' · <b>Total</b> Rs '+fmt(mkt+cash)+plHtml) : "";
    try{localStorage.setItem(LS,JSON.stringify({rows:rows,cash:document.getElementById("pf-cash").value}));}catch(e){}
  };
  window.pfEdit=function(i,k,v){rows[i][k]=v;pfSync();};
  window.pfDel=function(i){rows.splice(i,1);render();};
  window.pfAddRow=function(){rows.push({s:"",n:"",c:""});render();};
  window.pfAddPicks=function(){
    (DATA.picks||[]).forEach(function(p){
      if(!rows.some(function(r){return (r.s||"").toUpperCase()===p.symbol;}))
        rows.push({s:p.symbol,n:p.shares,c:p.price});
    });
    render();
  };
  function msg(t){var m=document.getElementById("pf-msg");m.textContent=t;setTimeout(function(){m.textContent="";},2500);}
  window.pfDownload=function(){
    var blob=new Blob([document.getElementById("pf-json").textContent],{type:"application/json"});
    var u=URL.createObjectURL(blob); var a=document.createElement("a");
    a.href=u; a.download="portfolio.json"; a.click(); URL.revokeObjectURL(u);
    msg("Downloaded — now commit it to data/portfolio.json");
  };
  window.pfCopy=function(){
    var t=document.getElementById("pf-json").textContent;
    (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject())
      .then(function(){msg("Copied ✓");},function(){msg("Select the text to copy");});
  };
  window.pfUpload=function(e){
    var f=e.target.files[0]; if(!f) return; var rd=new FileReader();
    rd.onload=function(){ try{ var d=JSON.parse(rd.result);
      rows=Object.keys(d.holdings||{}).map(function(k){return {s:k,n:d.holdings[k].shares,c:d.holdings[k].avg_cost};});
      document.getElementById("pf-cash").value=d.cash_pkr||0; render(); msg("Loaded "+rows.length+" holdings");
    }catch(err){msg("Could not read that file");} };
    rd.readAsText(f); e.target.value="";
  };
  render();
})();
</script>"""


def _portfolio_form(rec: dict, meta: dict) -> str:
    port = rec.get("portfolio", {}) or {}
    holdings = [{"symbol": s, "shares": v.get("shares"), "avg_cost": v.get("avg_cost")}
                for s, v in (port.get("holdings") or {}).items()]
    picks = [{"symbol": b["symbol"], "shares": b["shares"], "price": b["price"]}
             for b in rec.get("buys", [])]
    data = {"holdings": holdings, "cash": port.get("cash_pkr", 0),
            "picks": picks, "repo": meta.get("github_repo", ""),
            "prices": rec.get("prices", {})}   # so any typed symbol values live
    blob = json.dumps(data).replace("</", "<\\/")
    return _PF_FORM.replace("__PF_DATA__", blob)


def _kpi(label: str, val: str, sub: str = "", accent: bool = False) -> str:
    cls = "kpi accent" if accent else "kpi"
    sub = f'<div class="k-sub">{sub}</div>' if sub else ""
    return f'<div class="{cls}"><div class="k-label">{_esc(label)}</div>' \
           f'<div class="k-val">{val}</div>{sub}</div>'


def _kpi_row(rec: dict, meta: dict) -> str:
    pnl = rec.get("pnl", {}) or {}
    has = bool(pnl.get("holdings"))
    # Portfolio value
    if has:
        pv = _kpi("Portfolio value", f'Rs {_fmt(pnl.get("total_value"), 0)}',
                  f'{len(pnl["holdings"])} holding(s)')
    else:
        pv = _kpi("Portfolio value", "Rs 0", "No holdings yet — use the editor below")
    # Total P/L
    tp = pnl.get("total_pnl")
    if has and tp is not None:
        sign = "+" if tp >= 0 else ""
        cls = "pos" if tp >= 0 else "neg"
        pl = _kpi("Total profit / loss",
                  f'<span class="{cls}">{sign}Rs {_fmt(tp, 0)}</span>',
                  f'{sign}{_fmt(pnl.get("total_return_pct"), 1)}% on Rs {_fmt(pnl.get("invested_cost"), 0)} invested')
    else:
        pl = _kpi("Total profit / loss", "—",
                  "Add avg_cost in the editor to track gains")
    # This month
    nb = len(rec.get("buys", []))
    deploy = _kpi("This month to deploy", f'Rs {_fmt(rec.get("monthly_contribution"), 0)}',
                  f'{nb} buy(s) ready below' if nb else "No buy clears the rules today",
                  accent=True)
    # Market regime
    reg = (rec.get("research", {}) or {}).get("regime", {})
    br = (rec.get("research", {}) or {}).get("breadth", {})
    lbl = reg.get("label", "neutral")
    cls = {"risk-on": "pos", "risk-off": "neg"}.get(lbl, "")
    mk = _kpi("Market today",
              f'<span class="{cls}">{_esc(lbl.upper())}</span>',
              f'{br.get("pct_positive", "?")}% of stocks up')
    return f'<div class="kpis">{pv}{pl}{deploy}{mk}</div>'


def render_dashboard_html(rec: dict, meta: dict, history: list[dict] | None = None) -> str:
    cash = rec.get("cash_left_after_buys", 0)
    cash_note = (f'<div class="name" style="margin-top:8px">Cash left over after buys: '
                 f'Rs {_fmt(cash,0)} (carry to next month)</div>') if rec.get("buys") else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(meta.get('title','PSX Daily Advisor'))}</title><style>{_CSS}</style></head>
<body><div class="wrap">
  <div class="topbar">
    <div class="brand"><div class="logo">₨</div>
      <div><h1>{_esc(meta.get('title','PSX Daily Advisor'))}</h1>
      <div class="sub">Shariah-compliant · long-term · updated {_esc(meta.get('generated'))}</div></div></div>
    <div class="sub">{meta.get('eligible_count','?')} eligible of
     {meta.get('universe_count','?')} companies · {meta.get('history_sessions','?')} sessions</div>
  </div>

  {_kpi_row(rec, meta)}

  <nav class="tabs">
    <button class="tab active" data-tab="today">Today</button>
    <button class="tab" data-tab="portfolio">Portfolio</button>
    <button class="tab" data-tab="watchlist">Watchlist</button>
    <button class="tab" data-tab="news">News</button>
  </nav>

  <section class="panel" id="tab-today">
    <div class="card buy"><h2>This month — deploy Rs {_fmt(rec.get('monthly_contribution'),0)}</h2>
      {_buy_rows(rec.get('buys', []))}{cash_note}</div>
    <div class="grid">
      {_market_card(rec.get('research', {}))}
      <div class="card"><h2>Your holdings — action needed</h2>{_review_rows(rec.get('reviews', []))}</div>
    </div>
  </section>

  <section class="panel" id="tab-portfolio" hidden>
    <div class="grid">
      {_portfolio_card(rec.get('pnl', {}))}
      {_performance_card(rec, history)}
    </div>
    {_portfolio_form(rec, meta)}
  </section>

  <section class="panel" id="tab-watchlist" hidden>
    <div class="card"><h2>Top watchlist (highest-scoring eligible)</h2>
      <table><tr><th>Company</th><th>Score</th><th class="r">Price</th><th>Why</th></tr>
      {_watch_rows(rec.get('top_watchlist', []))}</table></div>
  </section>

  <section class="panel" id="tab-news" hidden>
    {_news_card(rec.get('research', {})) or '<div class="card"><h2>Latest market news</h2><div class="empty">No headlines available right now.</div></div>'}
  </section>

  <div class="disc">⚠️ {_esc(DISCLAIMER)}</div>
</div>
<script>
(function(){{
  var tabs=document.querySelectorAll('.tab'), KEY='psx_tab';
  function show(id){{
    document.querySelectorAll('.panel').forEach(function(p){{p.hidden=(p.id!=='tab-'+id);}});
    tabs.forEach(function(t){{t.classList.toggle('active',t.dataset.tab===id);}});
    try{{localStorage.setItem(KEY,id);}}catch(e){{}}
  }}
  tabs.forEach(function(t){{t.addEventListener('click',function(){{show(t.dataset.tab);}});}});
  var s=null; try{{s=localStorage.getItem(KEY);}}catch(e){{}}
  show(s&&document.getElementById('tab-'+s)?s:'today');
}})();
</script>
</body></html>"""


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
