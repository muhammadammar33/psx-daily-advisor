"""Fast, offline sanity tests for the engine logic (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psx import indicators, score, recommend, research, news


class _Q:  # tiny stand-in for a Quote
    def __init__(self, symbol, ldcp, current, volume, name=""):
        self.symbol, self.ldcp, self.current, self.volume = symbol, ldcp, current, volume
        self.name = name or symbol
        self.change = (current - ldcp) if (current and ldcp) else None


def test_indicators_short_history_is_graceful():
    rows = [{"close": 100 + i, "high": None, "low": None, "volume": 1000}
            for i in range(5)]
    ind = indicators.compute(rows)
    assert ind["sessions"] == 5
    assert ind["price"] == 104
    assert ind["sma200"] is None          # not enough history
    assert ind["trend_ref"] is not None    # falls back to a shorter window
    assert ind["above_trend"] is True      # rising series


def test_scoring_ranks_and_renormalises():
    cands = []
    for i, sym in enumerate(["A", "B", "C"]):
        closes = [10 + i + j * (i + 1) * 0.1 for j in range(60)]  # C rises fastest
        rows = [{"close": c, "high": None, "low": None, "volume": 100000}
                for c in closes]
        ind = indicators.compute(rows)
        ind["avg_volume"] = 100000 * (i + 1)
        cands.append({"symbol": sym, "name": sym, "sector": "X",
                      "ind": ind, "fund": None})
    weights = {"trend": 0.3, "momentum": 0.2, "value": 0.2,
               "income": 0.2, "liquidity": 0.1}
    scored = score.score_universe(cands, weights)
    assert scored[0]["symbol"] == "C"      # strongest trend+momentum+liquidity
    assert 0 <= scored[0]["score"] <= 100
    # value/income have no data -> omitted, weights renormalised, still scores
    assert scored[0]["subscores"]["value"] is None


def test_position_sizing_respects_cash_and_caps():
    scored = [
        {"symbol": "A", "name": "A", "sector": "TECH", "score": 90,
         "reasons": ["uptrend"], "ind": {}},
        {"symbol": "B", "name": "B", "sector": "CEMENT", "score": 80,
         "reasons": ["uptrend"], "ind": {}},
    ]
    rules = {"picks_per_month": 2, "max_weight_per_stock": 0.5,
             "max_weight_per_sector": 0.6, "exclude_symbols": []}
    prices = {"A": 100.0, "B": 50.0}
    rec = recommend.build_recommendation(
        scored, {"cash_pkr": 0, "holdings": {}}, rules,
        monthly_contribution=7500, eligible_symbols={"A", "B"},
        compliant_symbols={"A", "B"}, price_by_symbol=prices)
    assert len(rec["buys"]) == 2
    spent = sum(b["amount"] for b in rec["buys"])
    assert spent <= 7500                   # never overspends
    assert rec["cash_left_after_buys"] >= 0
    # each buy is whole shares
    for b in rec["buys"]:
        assert b["shares"] == int(b["shares"])
        assert abs(b["amount"] - b["shares"] * b["price"]) < 1e-6


def test_fundamentals_drive_value_and_income():
    # Two names, identical technicals; A is cheaper (low P/E) and pays more.
    def mk(sym, closes):
        rows = [{"close": c, "high": None, "low": None, "volume": 50000} for c in closes]
        ind = indicators.compute(rows)
        ind["avg_volume"] = 50000
        return {"symbol": sym, "name": sym, "sector": "X", "ind": ind}
    flat = [20.0] * 60
    a = mk("A", flat); a["fund"] = {"pe": 5.0, "dividend_yield": 10.0}
    b = mk("B", flat); b["fund"] = {"pe": 25.0, "dividend_yield": 1.0}
    weights = {"trend": 0.25, "momentum": 0.15, "value": 0.25,
               "income": 0.25, "liquidity": 0.10}
    scored = score.score_universe([a, b], weights)
    assert scored[0]["symbol"] == "A"          # cheaper + higher yield wins
    assert scored[0]["subscores"]["value"] is not None
    assert scored[0]["subscores"]["income"] is not None


def test_lossmaking_pe_is_not_trusted_and_excluded_from_picks():
    # A "cheap" P/E on a company that is actually losing money (negative EPS)
    # must NOT count as a value signal, must be flagged, and must not be picked.
    def mk(sym, closes):
        rows = [{"close": c, "high": None, "low": None, "volume": 50000} for c in closes]
        ind = indicators.compute(rows)
        ind["avg_volume"] = 50000
        ind["price"] = closes[-1]
        return {"symbol": sym, "name": sym, "sector": "X", "ind": ind}
    flat = [20.0] * 60
    loser = mk("LOSS", flat); loser["fund"] = {"pe": 4.0, "dividend_yield": 6.0, "eps": -5.0}
    good = mk("GOOD", flat); good["fund"] = {"pe": 9.0, "dividend_yield": 6.0, "eps": 3.0}
    weights = {"trend": 0.2, "momentum": 0.1, "value": 0.4, "income": 0.2, "liquidity": 0.1}
    scored = score.score_universe([loser, good], weights)
    by = {c["symbol"]: c for c in scored}
    # loss-maker's low P/E is NOT rewarded (value falls back to the cautious
    # MISSING_FUND default, 35), so the profitable name scores its value higher
    assert by["LOSS"]["loss_making"] is True
    assert by["GOOD"]["subscores"]["value"] > by["LOSS"]["subscores"]["value"]
    assert any("loss-making" in r for r in by["LOSS"]["reasons"])
    # and the recommender refuses to auto-buy the loss-maker
    rules = {"picks_per_month": 2, "exclude_lossmaking_for_picks": True,
             "max_weight_per_stock": 1.0, "max_weight_per_sector": 1.0,
             "exclude_symbols": []}
    rec = recommend.build_recommendation(
        scored, {"cash_pkr": 100000, "holdings": {}}, rules,
        monthly_contribution=100000, eligible_symbols={"LOSS", "GOOD"},
        compliant_symbols={"LOSS", "GOOD"},
        price_by_symbol={"LOSS": 20.0, "GOOD": 20.0})
    assert all(b["symbol"] != "LOSS" for b in rec["buys"])
    assert any(b["symbol"] == "GOOD" for b in rec["buys"])


def test_pnl_computes_gains_and_totals():
    port = {"cash_pkr": 100,
            "holdings": {"X": {"shares": 10, "avg_cost": 50.0},
                         "Y": {"shares": 5, "avg_cost": 200.0}}}
    prices = {"X": 60.0, "Y": 180.0}
    pnl = recommend.compute_pnl(port, prices, {"X": "Xco", "Y": "Yco"})
    assert pnl["invested_cost"] == 10 * 50 + 5 * 200      # 1500
    assert pnl["market_value"] == 10 * 60 + 5 * 180       # 1500
    assert pnl["total_pnl"] == 0.0                        # +100 on X, -100 on Y
    xrow = next(h for h in pnl["holdings"] if h["symbol"] == "X")
    assert xrow["pnl"] == 100.0 and round(xrow["pnl_pct"], 1) == 20.0
    assert pnl["total_value"] == 1500 + 100               # + cash


def test_noncompliant_holding_is_flagged_sell():
    rec = recommend.build_recommendation(
        scored=[], portfolio={"cash_pkr": 0, "holdings": {"HBL": {"shares": 10}}},
        rules={"picks_per_month": 2, "max_weight_per_stock": 0.2,
               "max_weight_per_sector": 0.35, "exclude_symbols": []},
        monthly_contribution=7500, eligible_symbols=set(),
        compliant_symbols=set(),  # HBL not compliant
        price_by_symbol={"HBL": 100.0})
    sells = [r for r in rec["reviews"] if r["action"] == "SELL"]
    assert sells and sells[0]["symbol"] == "HBL"


def test_market_breadth_and_regime():
    quotes = [_Q("A", 100, 102, 5000), _Q("B", 50, 49, 3000),
              _Q("C", 20, 21, 1000), _Q("D", 10, 10, 0)]
    br = research.market_breadth(quotes)
    assert br["advancers"] == 2 and br["decliners"] == 1
    assert br["pct_positive"] == round(2 / 3 * 100, 1)
    # proxy above its trend + positive breadth -> risk-on
    assert research.market_regime(br, 110.0, 100.0)["label"] == "risk-on"
    weak = {"advancers": 1, "decliners": 9, "pct_positive": 10.0}
    assert research.market_regime(weak, 90.0, 100.0)["label"] == "risk-off"


def test_sector_strength_ranks_by_avg_move():
    quotes = [_Q("A", 100, 105, 5000), _Q("B", 100, 103, 5000),   # TECH +4% avg
              _Q("C", 100, 98, 5000), _Q("D", 100, 96, 5000)]     # BANK -3% avg
    sec = {"A": "TECH", "B": "TECH", "C": "BANK", "D": "BANK"}
    out = research.sector_strength(quotes, sec, top_n=2)
    assert out["strongest"][0]["sector"] == "TECH"
    assert out["weakest"][0]["sector"] == "BANK"


def test_pakistan_relevance_filter():
    heads = [
        {"id": "1", "slug": "sbp-raises-policy-rate", "title": "", "url": ""},
        {"id": "2", "slug": "shanghai-copper-ends-week-higher", "title": "", "url": ""},
    ]
    rel = news.pakistan_relevant(heads)
    assert len(rel) == 1 and rel[0]["id"] == "1"


def test_fetch_quotes_closed_thin_and_layout_break():
    # fetch_quotes must sort "not enough data" into three buckets:
    #  • empty table (no data-srip)        -> MarketClosed (holiday/outage)
    #  • some parsed but below the floor    -> MarketClosed (degraded/thin feed)
    #  • rows present but none parse        -> RuntimeError (layout break)
    from psx import fetch_prices as fp

    class FakeResp:
        def __init__(self, text): self.text = text

    orig_get, orig_parse = fp.get, fp.parse_market_summary

    def run():
        err = None
        try:
            fp.fetch_quotes(session=object(), min_complete=250)
        except Exception as e:
            err = e
        return err

    try:
        # 1) empty market → MarketClosed
        fp.get = lambda s, u: FakeResp("<table><tr><td>No Data</td></tr></table>")
        fp.parse_market_summary = lambda _t: []
        assert isinstance(run(), fp.MarketClosed)

        # 2) thin/degraded feed: rows present, 107 parsed (< floor) → MarketClosed
        fp.get = lambda s, u: FakeResp('data-srip="X" ' * 107)
        fp.parse_market_summary = lambda _t: list(range(107))
        e = run()
        assert isinstance(e, fp.MarketClosed) and "107" in str(e), e

        # 3) layout break: rows present but none parse → RuntimeError (not Closed)
        fp.get = lambda s, u: FakeResp('data-srip="X" ' * 400)
        fp.parse_market_summary = lambda _t: []
        e = run()
        assert isinstance(e, RuntimeError) and not isinstance(e, fp.MarketClosed), e

        # 4) healthy feed → returns the quotes
        fp.parse_market_summary = lambda _t: list(range(400))
        assert fp.fetch_quotes(session=object(), min_complete=250) == list(range(400))
    finally:
        fp.get, fp.parse_market_summary = orig_get, orig_parse


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"\nAll {len(fns)} tests passed.")
