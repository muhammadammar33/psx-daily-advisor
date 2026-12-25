"""Inline SVG performance chart for the dashboard (no JS deps, works on Pages).

Draws your portfolio's total value over time against the amount you've invested
(cost basis) — the gap between the two lines is your profit/loss. Renders a
friendly placeholder until there's enough history.

Follows the dataviz method: change-over-time -> line chart; two series on ONE
shared PKR axis; recessive grid; direct end-labels (no legend-by-colour-alone);
native hover tooltips; colours that read on light and dark surfaces.
"""
from __future__ import annotations

import html


# accent (value) and muted (invested) read on both light and dark surfaces
C_VALUE = "#4c9aff"
C_INVEST = "#9aa0a6"
C_POS = "#2fbf71"
C_NEG = "#e5534b"


def _rows_with_data(history: list[dict]) -> list[dict]:
    out = []
    for r in history:
        tv = _f(r.get("total_value"))
        ic = _f(r.get("invested_cost"))
        if (tv or 0) > 0 or (ic or 0) > 0:
            out.append({"date": r.get("date"), "value": tv or 0.0,
                        "invested": ic or 0.0,
                        "pnl": _f(r.get("total_pnl")),
                        "ret": _f(r.get("total_return_pct"))})
    return out


def render_performance_svg(history: list[dict]) -> str:
    rows = _rows_with_data(history)
    if len(rows) < 2:
        return ('<div class="empty">Your performance chart appears here once '
                "you've invested and a few days of history have built up. "
                "(Add holdings with <code>avg_cost</code> to data/portfolio.json.)</div>")

    W, H = 820, 260
    padL, padR, padT, padB = 56, 70, 16, 28
    plotW, plotH = W - padL - padR, H - padT - padB

    vals = [r["value"] for r in rows] + [r["invested"] for r in rows]
    ymin, ymax = min(vals), max(vals)
    if ymax == ymin:
        ymax = ymin + 1
    span = ymax - ymin
    ymin -= span * 0.08
    ymax += span * 0.08

    n = len(rows)

    def X(i):
        return padL + (plotW * i / (n - 1))

    def Y(v):
        return padT + plotH * (1 - (v - ymin) / (ymax - ymin))

    def path(key):
        return " ".join(
            f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(r[key]):.1f}"
            for i, r in enumerate(rows))

    # subtle fill under the value line
    area = (f"M{X(0):.1f},{Y(rows[0]['value']):.1f} "
            + " ".join(f"L{X(i):.1f},{Y(r['value']):.1f}" for i, r in enumerate(rows))
            + f" L{X(n-1):.1f},{padT+plotH:.1f} L{X(0):.1f},{padT+plotH:.1f} Z")

    # y gridlines (3)
    grid = []
    for k in range(3):
        gv = ymin + (ymax - ymin) * k / 2
        gy = Y(gv)
        grid.append(f'<line x1="{padL}" y1="{gy:.1f}" x2="{padL+plotW}" y2="{gy:.1f}" '
                    f'stroke="currentColor" stroke-opacity="0.12"/>')
        grid.append(f'<text x="{padL-8}" y="{gy+4:.1f}" text-anchor="end" '
                    f'font-size="11" fill="currentColor" fill-opacity="0.55">Rs {gv:,.0f}</text>')

    # value point markers with native hover tooltips
    dots = []
    for i, r in enumerate(rows):
        pnl = r["pnl"]
        tip = (f"{r['date']}: value Rs {r['value']:,.0f}"
               + (f" · P&L {'+' if (pnl or 0) >= 0 else ''}Rs {pnl:,.0f} "
                  f"({'+' if (r['ret'] or 0) >= 0 else ''}{r['ret']:.1f}%)" if pnl is not None else ""))
        dots.append(f'<circle cx="{X(i):.1f}" cy="{Y(r["value"]):.1f}" r="3.2" '
                    f'fill="{C_VALUE}"><title>{html.escape(tip)}</title></circle>')

    last = rows[-1]
    lbl_val_y = Y(last["value"])
    lbl_inv_y = Y(last["invested"])
    if abs(lbl_val_y - lbl_inv_y) < 12:  # avoid label overlap
        lbl_inv_y = lbl_val_y + 12

    x0lbl = html.escape(str(rows[0]["date"]))
    x1lbl = html.escape(str(rows[-1]["date"]))

    return f"""<svg viewBox="0 0 {W} {H}" width="100%" role="img"
      aria-label="Portfolio value over time" style="color:var(--fg)">
      {''.join(grid)}
      <path d="{area}" fill="{C_VALUE}" fill-opacity="0.10"/>
      <path d="{path('invested')}" fill="none" stroke="{C_INVEST}" stroke-width="2"
        stroke-dasharray="5 4"/>
      <path d="{path('value')}" fill="none" stroke="{C_VALUE}" stroke-width="2.5"/>
      {''.join(dots)}
      <text x="{X(n-1)+6:.1f}" y="{lbl_val_y+4:.1f}" font-size="12" font-weight="700"
        fill="{C_VALUE}">Value</text>
      <text x="{X(n-1)+6:.1f}" y="{lbl_inv_y+4:.1f}" font-size="12"
        fill="{C_INVEST}">Invested</text>
      <text x="{padL}" y="{H-8}" font-size="11" fill="currentColor" fill-opacity="0.55">{x0lbl}</text>
      <text x="{padL+plotW}" y="{H-8}" text-anchor="end" font-size="11"
        fill="currentColor" fill-opacity="0.55">{x1lbl}</text>
    </svg>"""


def _f(x):
    if x is None or x == "":
        return None
    try:
        return float(x)
    except (ValueError, TypeError):
        return None
