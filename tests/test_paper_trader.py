import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

os.environ["TRADER_OFFLINE_MODE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.app import app
from src.market_service import load_snapshots, get_market_provenance, get_stock_quote, compute_baseline_forecast
from src.rag_analyst import generate_stock_explanation, explain_term_or_query_rag
from src.wallet_engine import PaperTradingSimulator


def test_verified_10y_market_data_and_provenance():
    prov = get_market_provenance()
    assert "Yahoo Finance" in prov["source_name"]
    assert "UTC" in prov["latest_market_as_of_utc"]
    stocks = load_snapshots()
    assert len(stocks) == 7
    nvda = get_stock_quote("NVDA")
    assert len(nvda["monthly_10y"]) >= 115
    assert len(nvda["daily_1y"]) >= 240
    assert nvda["bid"] < nvda["ask"]


def test_bull_base_bear_llm_scenarios():
    q = get_stock_quote("MSFT")
    fc = compute_baseline_forecast("MSFT")
    scen = generate_stock_explanation("MSFT", q, fc)
    s12 = scen["scenarios"]
    assert s12["bull_best_case"]["target_price"] > s12["base_case"]["target_price"] > s12["bear_worst_case"]["target_price"]
    assert "MSFT-CLOUD-BRIEF" in scen["citations"]


def test_market_term_and_trend_explainer():
    q = get_stock_quote("NVDA")
    fc = compute_baseline_forecast("NVDA")
    out = explain_term_or_query_rag("Explain 10Y CAGR, RSI, and Golden Cross trend", q, fc)
    assert "CAGR" in out["answer"]
    assert "RSI" in out["answer"]


def test_market_limit_stoploss_slippage_and_sim_triggers():
    sim = PaperTradingSimulator(initial_cash=100000.0, slippage_bps=5.0, commission_per_trade=1.0)
    fill = sim.submit_order("AAPL", "BUY", 20, "MARKET")
    assert fill["status"] == "FILLED"
    assert fill["fee"] == 1.0

    # Place protective STOP_LOSS 2% below current price, then shock market -4% to verify auto-trigger!
    cur_px = sim.get_book_quote("AAPL")["price"]
    stop_px = round(cur_px * 0.98, 2)
    wo = sim.submit_order("AAPL", "SELL", 20, "STOP_LOSS", trigger_price=stop_px)
    assert wo["status"] == "WORKING"

    step_res = sim.step_market_simulation(shock_pct=-4.0)
    assert len(step_res["triggered_fills"]) == 1
    assert step_res["portfolio"]["holdings"] == []


def test_cooldown_guardrail_and_concentration_warning():
    sim = PaperTradingSimulator(initial_cash=50000.0, cooldown_seconds=86400)
    # Buy >30% of portfolio in MSFT -> triggers concentration risk alert
    sim.submit_order("MSFT", "BUY", 45, "MARKET")
    snap = sim.snapshot()
    assert len(snap["risk_warnings"]) == 1

    with pytest.raises(PermissionError):
        sim.reset_wallet()

    unlocked = sim.reset_wallet(now_ts=sim.last_wallet_reset_ts + 86401)
    assert unlocked["cash"] == 50000.0


def test_fastapi_endpoints():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/stocks/NVDA/scenarios").status_code == 200
    assert client.post("/rag/query", json={"question": "Explain drawdown", "symbol": "JPM"}).status_code == 200
    setup = client.post("/trades/intraday-setup", json={"symbol": "MSFT", "side": "BUY", "qty": 20, "horizon_hours": 4})
    assert setup.status_code == 200
    body = setup.json()
    assert 55.0 <= body["win_probability_pct"] <= 60.0
    assert body["target_price"] > body["entry_price"] > body["suggested_stop_price"]
    assert client.post("/wallet/reset").status_code == 429
