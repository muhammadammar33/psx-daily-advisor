"""Fast, offline sanity tests for the engine logic (no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psx import indicators, score, recommend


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


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"\nAll {len(fns)} tests passed.")
