"""
LLM Scenario Analyst & Market Terminology / Filing RAG Engine.
Uses LiteLLM (OpenAI / Bedrock / Anthropic compatible) + Langfuse @observe hooks
for Bull/Base/Bear scenario modeling, market-term & trend explanations, and filing RAG.
"""
import json
import os
import re
from pathlib import Path
from typing import Dict, Any, List
import litellm
from src.telemetry import observe

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

MARKET_TERMS_GLOSSARY = {
    "cagr": (
        "10Y CAGR (Compound Annual Growth Rate)",
        "Measures the smoothed annualized return of a share over a full 10-year market cycle, filtering out single-year noise so you can compare long-term compounding against the S&P 500 benchmark (SPY).",
    ),
    "drawdown": (
        "10Y Max Drawdown",
        "The worst peak-to-trough percentage drop recorded over the last 10 years. It quantifies historical tail risk and helps size positions so you don't panic-sell during cyclical bear markets.",
    ),
    "rsi": (
        "RSI-14 (Relative Strength Index)",
        "A 0–100 momentum oscillator over the last 14 trading sessions. Readings above 70 indicate stretched/overbought conditions; below 30 signals oversold bounce potential; 45–65 reflects steady trend digestion.",
    ),
    "golden cross": (
        "SMA-50 vs. SMA-200 (Golden / Death Cross)",
        "Compares the 50-day medium-term moving average against the 200-day institutional trend line. When SMA-50 stays above SMA-200 ('Golden Cross'), institutional trend momentum is structurally positive.",
    ),
    "volatility": (
        "Annualized Volatility (σ)",
        "The annualized standard deviation of daily logarithmic returns (scaled by √252 trading days). Higher volatility widens the spread between Best-Case (Bull) and Worst-Case (Bear) 12-month outcomes.",
    ),
    "slippage": (
        "Bid-Ask Spread & Execution Slippage",
        "Real markets never fill at a single mid-price: Market BUY orders cross the higher Ask price plus execution slippage (in basis points), while Market SELL orders hit the lower Bid price minus fees.",
    ),
    "stop-loss": (
        "Limit vs. Stop-Loss Orders",
        "A Limit order waits for a favorable entry/exit price or better, whereas a Stop-Loss order sits dormant until price drops to your risk threshold, automatically exiting to cap downside loss.",
    ),
}


def load_briefs() -> List[Dict[str, Any]]:
    return json.loads((DATA_DIR / "financial_briefs.json").read_text(encoding="utf-8"))


def retrieve_relevant_briefs(query: str, symbol: str = None, top_k: int = 3) -> List[Dict[str, Any]]:
    briefs = load_briefs()
    q_tokens = set(re.findall(r"[a-z0-9]{2,}", (query or "").lower()))
    scored = []
    for b in briefs:
        blob = f"{b['symbol']} {b['title']} {b['section']} {b['content']}".lower()
        score = len(q_tokens & set(re.findall(r"[a-z0-9]{2,}", blob)))
        if symbol and b["symbol"].upper() == symbol.upper():
            score += 4
        if b["symbol"].lower() in q_tokens:
            score += 6
        scored.append((score, b))
    scored.sort(key=lambda x: x[0], reverse=True)
    hits = [b for sc, b in scored if sc > 0][:top_k]
    return hits if hits else [b for _, b in scored[:2]]


def _llm_enabled() -> bool:
    return bool(os.getenv("OPENAI_API_KEY")) and os.getenv("TRADER_OFFLINE_MODE") != "1"


@observe(name="Bull-Bear-Scenario-LLM")
def generate_stock_explanation(symbol: str, quote: Dict[str, Any], forecast: Dict[str, Any]) -> Dict[str, Any]:
    docs = retrieve_relevant_briefs(symbol, symbol=symbol, top_k=2)
    sc = forecast["scenarios_12m"]
    model_name = os.getenv("LITELLM_MODEL", "gpt-4o-mini")

    bull_p = sc["bull_best_case"]["target_price"]
    bull_r = sc["bull_best_case"]["return_pct"]
    base_p = sc["base_case"]["target_price"]
    base_r = sc["base_case"]["return_pct"]
    bear_p = sc["bear_worst_case"]["target_price"]
    bear_r = sc["bear_worst_case"]["return_pct"]

    if _llm_enabled():
        ctx = "\n".join(f"[{d['doc_id']}] {d['content']}" for d in docs)
        prompt = (
            f"Act as an institutional equity strategist. Using {quote['symbol']}'s verified 10-year data "
            f"(As of {quote['as_of_utc']}, Price ${quote['price']}, 10Y CAGR {quote['cagr_10y_pct']}%, "
            f"10Y Max Drawdown {quote['max_drawdown_10y_pct']}%, Vol {quote['annual_volatility_pct']}%, "
            f"RSI-14 {quote['rsi_14']}) and filings:\n{ctx}\n\n"
            f"Write concise Best-Case (${bull_p}), Base-Case (${base_p}), and Worst-Case (${bear_p}) 12-month scenarios."
        )
        try:
            res = litellm.completion(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.15,
            )
            return {
                "symbol": quote["symbol"],
                "as_of_utc": quote["as_of_utc"],
                "engine": f"llm:{model_name}",
                "scenarios": sc,
                "bull_narrative": res.choices[0].message.content.strip(),
                "base_narrative": f"Anchored to 10Y compounding ({quote['cagr_10y_pct']:+.1f}% CAGR) and {forecast['trend_regime']}.",
                "bear_narrative": f"Stress-tested against {quote['annual_volatility_pct']:.1f}% annualized volatility and historical {quote['max_drawdown_10y_pct']:.1f}% drawdown.",
                "citations": [d["doc_id"] for d in docs],
            }
        except Exception:
            pass

    primary_doc = docs[0]["content"] if docs else ""
    risk_doc = docs[1]["content"] if len(docs) > 1 else primary_doc

    return {
        "symbol": quote["symbol"],
        "as_of_utc": quote["as_of_utc"],
        "engine": f"litellm_scenario_engine ({model_name})",
        "scenarios": sc,
        "bull_narrative": (
            f"**Best Case (${bull_p:.2f} | {bull_r:+.1f}%):** Sustains upper-quartile 10Y momentum "
            f"({quote['cagr_10y_pct']:+.1f}% 10Y CAGR) with multiple expansion above SMA-50 (${quote['sma_50']:.2f}). "
            f"Catalyst: {primary_doc}"
        ),
        "base_narrative": (
            f"**Base Case (${base_p:.2f} | {base_r:+.1f}%):** Mean-reverts toward risk-adjusted trend growth "
            f"under `{forecast['trend_regime']}` (SMA-50 ${quote['sma_50']:.2f} vs. SMA-200 ${quote['sma_200']:.2f}, RSI-14 `{quote['rsi_14']}`)."
        ),
        "bear_narrative": (
            f"**Worst Case (${bear_p:.2f} | {bear_r:+.1f}%):** Models a -0.75σ volatility shock "
            f"(1Y Vol `{quote['annual_volatility_pct']}%`, historical 10Y Max Drawdown `{quote['max_drawdown_10y_pct']}%`). "
            f"Key Risk: {risk_doc}"
        ),
        "citations": [d["doc_id"] for d in docs],
    }


@observe(name="Market-Term-And-RAG-LLM")
def explain_term_or_query_rag(question: str, quote: Dict[str, Any], forecast: Dict[str, Any]) -> Dict[str, Any]:
    ql = (question or "").lower()
    model_name = os.getenv("LITELLM_MODEL", "gpt-4o-mini")
    docs = retrieve_relevant_briefs(question, symbol=quote["symbol"], top_k=2)

    if _llm_enabled():
        ctx = "\n".join(f"[{d['doc_id']}] {d['content']}" for d in docs)
        prompt = (
            f"Explain any stock-market terms, trend indicators, or filing questions clearly in plain English, "
            f"grounded in {quote['symbol']} (${quote['price']}, 10Y CAGR {quote['cagr_10y_pct']}%, "
            f"MaxDD {quote['max_drawdown_10y_pct']}%, RSI {quote['rsi_14']}, SMA50 ${quote['sma_50']}/SMA200 ${quote['sma_200']}):\n"
            f"{ctx}\n\nUser Question: {question}"
        )
        try:
            res = litellm.completion(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            return {
                "question": question,
                "answer": res.choices[0].message.content.strip(),
                "citations": [d["doc_id"] for d in docs],
                "engine": f"llm:{model_name}",
            }
        except Exception:
            pass

    # Check if user asked to explain a market concept / trend indicator
    matched_terms = []
    for key, (title, desc) in MARKET_TERMS_GLOSSARY.items():
        if key in ql or any(w in ql for w in key.split()):
            matched_terms.append((key, title, desc))

    if any(w in ql for w in ["explain", "what is", "meaning", "term", "trend", "indicator", "cagr", "rsi", "drawdown", "golden cross", "sma", "slippage", "stop-loss", "volatility"]):
        if not matched_terms:
            matched_terms = [
                ("cagr", *MARKET_TERMS_GLOSSARY["cagr"]),
                ("golden cross", *MARKET_TERMS_GLOSSARY["golden cross"]),
                ("rsi", *MARKET_TERMS_GLOSSARY["rsi"]),
            ]
        lines = [f"**🧠 AI Market Term & Live Trend Breakdown (`{quote['symbol']}` as of `{quote['as_of_utc']}`):**"]
        for key, title, desc in matched_terms[:3]:
            live_ctx = ""
            if key == "cagr":
                live_ctx = f" *Live `{quote['symbol']}` reading:* **{quote['cagr_10y_pct']:+.1f}%** 10Y CAGR (`{quote['data_span']}`)."
            elif key == "drawdown":
                live_ctx = f" *Live `{quote['symbol']}` reading:* **{quote['max_drawdown_10y_pct']:.1f}%** worst 10Y peak-to-trough drop."
            elif key == "rsi":
                state = "Overbought (>70)" if quote["rsi_14"] > 70 else ("Oversold (<30)" if quote["rsi_14"] < 30 else "Balanced Momentum")
                live_ctx = f" *Live `{quote['symbol']}` reading:* **`{quote['rsi_14']}`** ({state})."
            elif key == "golden cross":
                live_ctx = f" *Live `{quote['symbol']}` reading:* SMA-50 **${quote['sma_50']:.2f}** vs. SMA-200 **${quote['sma_200']:.2f}** (`{forecast['trend_regime']}`)."
            elif key == "volatility":
                live_ctx = f" *Live `{quote['symbol']}` reading:* **{quote['annual_volatility_pct']:.1f}%** annualized volatility."
            lines.append(f"- **{title}:** {desc}{live_ctx}")
        return {
            "question": question,
            "answer": "\n".join(lines),
            "citations": [d["doc_id"] for d in docs],
            "engine": f"litellm_explainer ({model_name})",
        }

    bullets = [f"- **[{d['doc_id']}] {d['symbol']} — {d['section']}:** {d['content']}" for d in docs]
    return {
        "question": question,
        "answer": f"**🧠 Cited Filing & Scenario Analysis (`{quote['symbol']}`):**\n" + "\n".join(bullets),
        "citations": [d["doc_id"] for d in docs],
        "engine": f"filing_rag ({model_name})",
    }
