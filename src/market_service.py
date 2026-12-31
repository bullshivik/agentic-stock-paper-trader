import json
import os
from pathlib import Path
from typing import Dict, Any, List
import requests

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_snapshots() -> List[Dict[str, Any]]:
    return json.loads((DATA_DIR / "market_snapshots.json").read_text(encoding="utf-8"))


def get_stock_quote(symbol: str) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    snapshots = {s["symbol"]: s for s in load_snapshots()}
    if sym not in snapshots:
        raise KeyError(f"Unsupported ticker '{sym}'")

    item = dict(snapshots[sym])
    item["source"] = "local_snapshot"

    api_key = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()
    if api_key and os.getenv("TRADER_OFFLINE_MODE") != "1":
        try:
            resp = requests.get(
                "https://www.alphavantage.co/query",
                params={"function": "GLOBAL_QUOTE", "symbol": sym, "apikey": api_key},
                timeout=3.0,
            )
            gq = resp.json().get("Global Quote", {})
            if gq.get("05. price"):
                item["price"] = round(float(gq["05. price"]), 2)
                item["prev_close"] = round(float(gq.get("08. previous close", item["prev_close"])), 2)
                item["source"] = "alpha_vantage_live"
        except Exception:
            pass

    chg = round(item["price"] - item["prev_close"], 2)
    chg_pct = round((chg / item["prev_close"]) * 100.0, 2) if item["prev_close"] else 0.0
    item["change"] = chg
    item["change_pct"] = chg_pct
    return item


def compute_baseline_forecast(symbol: str, horizon_days: int = 5) -> Dict[str, Any]:
    quote = get_stock_quote(symbol)
    hist: List[float] = quote["history"]
    sma_5 = round(sum(hist[-5:]) / 5.0, 2)
    sma_20 = round(sum(hist) / len(hist), 2)
    daily_drift = (hist[-1] - hist[-6]) / 5.0
    projected = [round(quote["price"] + daily_drift * d, 2) for d in range(1, horizon_days + 1)]

    if sma_5 > sma_20 * 1.01 and daily_drift > 0:
        stance = "BULLISH_MOMENTUM"
    elif sma_5 < sma_20 * 0.995 and daily_drift < 0:
        stance = "DEFENSIVE_PULLBACK"
    else:
        stance = "NEUTRAL_RANGE"

    return {
        "symbol": quote["symbol"],
        "current_price": quote["price"],
        "sma_5": sma_5,
        "sma_20": sma_20,
        "daily_drift": round(daily_drift, 2),
        "horizon_days": horizon_days,
        "projected_prices": projected,
        "target_price": projected[-1],
        "signal": stance,
    }
