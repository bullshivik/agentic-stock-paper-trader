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
from src.market_service import compute_baseline_forecast
from src.rag_analyst import generate_stock_explanation, query_financial_rag
from src.wallet_engine import PaperTradingWallet


def test_health_and_stocks_list():
    client = TestClient(app)
    assert client.get("/health").json()["tickers"] == 6
    stocks = client.get("/stocks").json()
    assert len(stocks) == 6
    assert any(s["symbol"] == "NVDA" for s in stocks)


def test_baseline_forecast_and_ai_explanation():
    fc = compute_baseline_forecast("NVDA")
    assert fc["sma_5"] > 0 and fc["sma_20"] > 0
    assert len(fc["projected_prices"]) == 5
    exp = generate_stock_explanation("NVDA")
    assert "NVDA-Q3-BRIEF" in exp["citations"]


def test_financial_filing_rag_citations():
    ans = query_financial_rag("What drove Microsoft Azure AI growth?", symbol="MSFT")
    assert "MSFT-CLOUD-BRIEF" in ans["citations"]
    assert "33%" in ans["answer"]


def test_buy_sell_pnl_and_insufficient_guards():
    w = PaperTradingWallet(initial_cash=10000.0, cooldown_seconds=3600)
    t1 = w.execute_order("NVDA", "BUY", 10)
    assert t1["side"] == "BUY"
    snap = w.snapshot()
    assert snap["holdings"][0]["qty"] == 10

    with pytest.raises(ValueError):
        w.execute_order("NVDA", "SELL", 25)

    with pytest.raises(ValueError):
        w.execute_order("MSFT", "BUY", 500)

    w.execute_order("NVDA", "SELL", 4)
    assert w.snapshot()["holdings"][0]["qty"] == 6


def test_wallet_cooldown_guardrail_blocks_impulsive_reset():
    w = PaperTradingWallet(initial_cash=100000.0, cooldown_seconds=86400)
    w.execute_order("AAPL", "BUY", 5)
    with pytest.raises(PermissionError):
        w.reset_wallet()

    # After 24h + 1s elapsed, reset succeeds cleanly
    reset_snap = w.reset_wallet(now_ts=w.last_wallet_reset_ts + 86401)
    assert reset_snap["cash"] == 100000.0
    assert len(reset_snap["holdings"]) == 0


def test_fastapi_order_and_cooldown_http_status():
    client = TestClient(app)
    r_buy = client.post("/trades/execute", json={"symbol": "AMZN", "side": "BUY", "qty": 5})
    assert r_buy.status_code == 200
    r_reset = client.post("/wallet/reset")
    assert r_reset.status_code == 429


def test_pages_demo_bundle_sync():
    from scripts.export_pages_demo import build_bundle
    b = build_bundle()
    assert len(b["stocks"]) == 6
    assert len(b["briefs"]) >= 7
