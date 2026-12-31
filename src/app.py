from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

from src.market_service import (
    load_snapshots,
    get_market_provenance,
    get_stock_quote,
    compute_baseline_forecast,
    evaluate_intraday_setup,
)
from src.rag_analyst import generate_stock_explanation, explain_term_or_query_rag
from src.wallet_engine import PaperTradingSimulator

app = FastAPI(
    title="PulseDesk — 10Y Stock Intelligence & Paper-Trading Simulator API",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SIM = PaperTradingSimulator()


class OrderRequest(BaseModel):
    symbol: str
    side: str
    qty: int
    order_type: str = "MARKET"
    trigger_price: float | None = None


class RagRequest(BaseModel):
    question: str
    symbol: str = "NVDA"


class SimStepRequest(BaseModel):
    shock_pct: float | None = None


class IntradaySetupRequest(BaseModel):
    symbol: str = "MSFT"
    side: str = "BUY"
    qty: int = 20
    horizon_hours: int = 4


@app.get("/health")
def health():
    prov = get_market_provenance()
    return {"status": "ok", "tickers": len(load_snapshots()), **prov}


@app.get("/stocks")
def list_stocks():
    return {
        "provenance": get_market_provenance(),
        "stocks": [SIM.get_book_quote(s["symbol"]) for s in load_snapshots()],
    }


@app.get("/stocks/{symbol}/scenarios")
def stock_scenarios(symbol: str):
    try:
        q = get_stock_quote(symbol)
        fc = compute_baseline_forecast(symbol)
        return generate_stock_explanation(symbol, q, fc)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/rag/query")
def rag_or_term_query(req: RagRequest):
    try:
        q = get_stock_quote(req.symbol)
        fc = compute_baseline_forecast(req.symbol)
        return explain_term_or_query_rag(req.question, q, fc)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/portfolio")
def get_portfolio():
    return SIM.snapshot()


@app.post("/trades/intraday-setup")
def preview_intraday_setup(req: IntradaySetupRequest):
    try:
        bk = SIM.get_book_quote(req.symbol)
        return evaluate_intraday_setup(req.symbol, req.side, req.qty, req.horizon_hours, bk["price"])
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/trades/execute")
def execute_trade(req: OrderRequest):
    try:
        order = SIM.submit_order(req.symbol, req.side, req.qty, req.order_type, req.trigger_price)
        return {"order": order, "portfolio": SIM.snapshot()}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/sim/step")
def step_sim(req: SimStepRequest):
    return SIM.step_market_simulation(shock_pct=req.shock_pct)


@app.post("/wallet/reset")
def reset_wallet():
    try:
        return SIM.reset_wallet()
    except PermissionError as e:
        raise HTTPException(status_code=429, detail=str(e))
