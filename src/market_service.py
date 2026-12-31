"""
Market Data & 10-Year Quantitative Regime Service.
Loads verified 10-year monthly + 1-year daily Yahoo Finance exchange series,
supports live quote refresh, and computes SMA regime + Bull/Base/Bear price targets.
"""
import json
import os
import ssl
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SSL_CTX = ssl.create_default_context()


def load_market_dataset() -> Dict[str, Any]:
    return json.loads((DATA_DIR / "market_snapshots.json").read_text(encoding="utf-8"))


def load_snapshots() -> List[Dict[str, Any]]:
    return load_market_dataset()["stocks"]


def get_market_provenance() -> Dict[str, str]:
    ds = load_market_dataset()
    return {
        "source_name": ds.get("source_name", "Yahoo Finance Exchange Feed"),
        "source_url": ds.get("source_url", "https://finance.yahoo.com"),
        "fetched_at_utc": ds.get("fetched_at_utc", ""),
        "latest_market_as_of_utc": ds.get("latest_market_as_of_utc", ""),
    }


def get_stock_quote(symbol: str) -> Dict[str, Any]:
    sym = symbol.upper().strip()
    by_sym = {s["symbol"]: s for s in load_snapshots()}
    if sym not in by_sym:
        raise KeyError(f"Unsupported ticker '{sym}'")

    item = dict(by_sym[sym])
    if os.getenv("LIVE_YAHOO_REFRESH") == "1" and os.getenv("TRADER_OFFLINE_MODE") != "1":
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=5d&interval=1d"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, context=SSL_CTX, timeout=4) as resp:
                meta = json.loads(resp.read().decode("utf-8"))["chart"]["result"][0]["meta"]
                if meta.get("regularMarketPrice"):
                    p = round(float(meta["regularMarketPrice"]), 2)
                    item["price"] = p
                    half_sp = max(0.01, round(p * 0.00015, 2))
                    item["bid"] = round(p - half_sp, 2)
                    item["ask"] = round(p + half_sp, 2)
                    ts = int(meta.get("regularMarketTime") or 0)
                    if ts:
                        item["as_of_utc"] = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        except Exception:
            pass
    return item


def compute_baseline_forecast(symbol: str) -> Dict[str, Any]:
    st = get_stock_quote(symbol)
    price = float(st["price"])
    sma_50 = float(st["sma_50"])
    sma_200 = float(st["sma_200"])
    cagr = float(st["cagr_10y_pct"]) / 100.0
    vol = float(st["annual_volatility_pct"]) / 100.0
    rsi = float(st["rsi_14"])

    # Dampened 12M expected drift anchored to 10Y CAGR (capped for prudence) + SMA regime
    anchored_drift = min(0.24, max(0.05, cagr * 0.65))
    if sma_50 >= sma_200:
        trend_regime = "GOLDEN_CROSS_UPTREND"
    else:
        trend_regime = "BELOW_200DMA_CONSOLIDATION"
        anchored_drift *= 0.75

    base_12m = round(price * (1.0 + anchored_drift), 2)
    bull_12m = round(price * (1.0 + anchored_drift + 0.85 * vol), 2)
    bear_12m = round(price * max(0.45, 1.0 - 0.75 * vol), 2)

    return {
        "symbol": st["symbol"],
        "as_of_utc": st["as_of_utc"],
        "data_span": st["data_span"],
        "current_price": price,
        "sma_20": st["sma_20"],
        "sma_50": sma_50,
        "sma_200": sma_200,
        "rsi_14": rsi,
        "cagr_10y_pct": st["cagr_10y_pct"],
        "max_drawdown_10y_pct": st["max_drawdown_10y_pct"],
        "annual_volatility_pct": st["annual_volatility_pct"],
        "trend_regime": trend_regime,
        "scenarios_12m": {
            "bull_best_case": {
                "target_price": bull_12m,
                "return_pct": round(((bull_12m / price) - 1.0) * 100.0, 1),
                "probability_pct": 25,
            },
            "base_case": {
                "target_price": base_12m,
                "return_pct": round(((base_12m / price) - 1.0) * 100.0, 1),
                "probability_pct": 50,
            },
            "bear_worst_case": {
                "target_price": bear_12m,
                "return_pct": round(((bear_12m / price) - 1.0) * 100.0, 1),
                "probability_pct": 25,
            },
        },
    }
