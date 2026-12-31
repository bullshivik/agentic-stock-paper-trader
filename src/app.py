from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

from src.market_service import load_snapshots, get_stock_quote, compute_baseline_forecast
from src.rag_analyst import generate_stock_explanation, query_financial_rag
from src.wallet_engine import PaperTradingWallet

app = FastAPI(
    title="Agentic Stock AI & Paper-Trading API",
    version="1.0.0",
    description="Market quotes, baseline SMA forecasting, LLM/RAG stock research, and cooldown-guarded paper trading.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WALLET = PaperTradingWallet()


class OrderRequest(BaseModel):
    symbol: str
    side: str
    qty: int


class RagRequest(BaseModel):
    question: str
    symbol: str | None = None


class WatchlistRequest(BaseModel):
    symbol: str


@app.get("/health")
def health():
    return {"status": "ok", "tickers": len(load_snapshots())}


@app.get("/stocks")
def list_stocks():
    return [get_stock_quote(s["symbol"]) for s in load_snapshots()]


@app.get("/stocks/{symbol}/forecast")
def stock_forecast(symbol: str):
    try:
        return compute_baseline_forecast(symbol)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/stocks/{symbol}/explain")
def stock_explain(symbol: str):
    try:
        return generate_stock_explanation(symbol)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/rag/query")
def rag_query(req: RagRequest):
    return query_financial_rag(req.question, symbol=req.symbol)


@app.get("/portfolio")
def get_portfolio():
    return WALLET.snapshot()


@app.post("/watchlist/toggle")
def toggle_watchlist(req: WatchlistRequest):
    try:
        return {"watchlist": WALLET.toggle_watchlist(req.symbol)}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/trades/execute")
def execute_trade(req: OrderRequest):
    try:
        trade = WALLET.execute_order(req.symbol, req.side, req.qty)
        return {"trade": trade, "portfolio": WALLET.snapshot()}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/wallet/reset")
def reset_wallet():
    try:
        return WALLET.reset_wallet()
    except PermissionError as e:
        raise HTTPException(status_code=429, detail=str(e))
