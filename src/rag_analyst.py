import json
import os
import re
from pathlib import Path
from typing import Dict, Any, List
import litellm
from src.market_service import get_stock_quote, compute_baseline_forecast
from src.telemetry import observe

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_briefs() -> List[Dict[str, Any]]:
    return json.loads((DATA_DIR / "financial_briefs.json").read_text(encoding="utf-8"))


def retrieve_relevant_briefs(query: str, symbol: str = None, top_k: int = 3) -> List[Dict[str, Any]]:
    briefs = load_briefs()
    q_tokens = set(re.findall(r"[a-z0-9]{2,}", (query or "").lower()))
    scored = []
    for b in briefs:
        text_blob = f"{b['symbol']} {b['title']} {b['section']} {b['content']}".lower()
        b_tokens = set(re.findall(r"[a-z0-9]{2,}", text_blob))
        score = len(q_tokens & b_tokens)
        if symbol and b["symbol"].upper() == symbol.upper():
            score += 4
        if b["symbol"].lower() in q_tokens:
            score += 5
        scored.append((score, b))
    scored.sort(key=lambda x: x[0], reverse=True)
    matches = [b for sc, b in scored if sc > 0][:top_k]
    return matches if matches else [b for _, b in scored[:2]]


def _llm_enabled() -> bool:
    return bool(os.getenv("OPENAI_API_KEY")) and os.getenv("TRADER_OFFLINE_MODE") != "1"


@observe(name="Stock-Thesis-LLM-Generator")
def generate_stock_explanation(symbol: str) -> Dict[str, Any]:
    quote = get_stock_quote(symbol)
    fc = compute_baseline_forecast(symbol)
    docs = retrieve_relevant_briefs(symbol, symbol=symbol, top_k=2)
    model_name = os.getenv("LITELLM_MODEL", "gpt-4o-mini")

    if _llm_enabled():
        ctx = "\n".join(f"[{d['doc_id']}] {d['content']}" for d in docs)
        prompt = (
            f"Write a concise 3-bullet institutional research brief for {quote['symbol']} ({quote['name']}) "
            f"at ${quote['price']} ({quote['change_pct']}%), 5d SMA ${fc['sma_5']} vs 20d SMA ${fc['sma_20']}, "
            f"signal {fc['signal']}, citing filing IDs:\n{ctx}"
        )
        try:
            res = litellm.completion(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            return {
                "symbol": quote["symbol"],
                "signal": fc["signal"],
                "engine": f"llm:{model_name}",
                "thesis": res.choices[0].message.content.strip(),
                "citations": [d["doc_id"] for d in docs],
            }
        except Exception:
            pass

    cite_summary = " ".join(f"[{d['doc_id']}] {d['content']}" for d in docs)
    thesis = (
        f"**{quote['symbol']} ({quote['name']})** trades at **${quote['price']:.2f}** ({quote['change_pct']:+.2f}%) "
        f"with 5-day SMA **${fc['sma_5']:.2f}** vs. 20-day SMA **${fc['sma_20']:.2f}** (`{fc['signal']}`, "
        f"5-day baseline target **${fc['target_price']:.2f}**).\n\n"
        f"**Filing Evidence:** {cite_summary}"
    )
    return {
        "symbol": quote["symbol"],
        "signal": fc["signal"],
        "engine": f"hybrid_rag_ready ({model_name})",
        "thesis": thesis,
        "citations": [d["doc_id"] for d in docs],
    }


@observe(name="Financial-Filing-RAG-Query")
def query_financial_rag(question: str, symbol: str = None) -> Dict[str, Any]:
    docs = retrieve_relevant_briefs(question, symbol=symbol, top_k=3)
    model_name = os.getenv("LITELLM_MODEL", "gpt-4o-mini")

    if _llm_enabled():
        ctx = "\n".join(f"[{d['doc_id']} | {d['symbol']}] {d['content']}" for d in docs)
        prompt = (
            f"Answer the user's financial research question strictly using the filing excerpts below and cite [DOC_ID]:\n"
            f"{ctx}\n\nQuestion: {question}"
        )
        try:
            res = litellm.completion(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            return {
                "question": question,
                "answer": res.choices[0].message.content.strip(),
                "citations": [d["doc_id"] for d in docs],
                "engine": f"llm:{model_name}",
            }
        except Exception:
            pass

    bullets = [
        f"- **[{d['doc_id']}] {d['symbol']} — {d['section']}:** {d['content']}"
        for d in docs
    ]
    return {
        "question": question,
        "answer": "**Grounded Filing Evidence:**\n" + "\n".join(bullets),
        "citations": [d["doc_id"] for d in docs],
        "engine": f"filing_rag ({model_name})",
    }
