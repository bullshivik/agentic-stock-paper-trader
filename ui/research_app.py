"""Streamlit Interface 1 of 2: Stock Research, Baseline Forecasting & Financial Filing RAG."""
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_snapshots, get_stock_quote, compute_baseline_forecast
from src.rag_analyst import generate_stock_explanation, query_financial_rag

st.set_page_config(page_title="Agentic Stock Research & RAG", page_icon="📊", layout="wide")
st.title("📊 Agentic Stock AI — Research & Financial Filing RAG")
st.caption("Dedicated research interface separated from trade execution (Langfuse-instrumented).")

symbols = [s["symbol"] for s in load_snapshots()]
selected = st.selectbox("Select Ticker", symbols)

quote = get_stock_quote(selected)
fc = compute_baseline_forecast(selected)

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"{quote['symbol']} Price", f"${quote['price']:.2f}", f"{quote['change_pct']:+.2f}%")
c2.metric("5d / 20d SMA", f"${fc['sma_5']:.2f} / ${fc['sma_20']:.2f}")
c3.metric("5-Day Baseline Target", f"${fc['target_price']:.2f}")
c4.metric("Signal", fc["signal"])

st.line_chart(quote["history"] + fc["projected_prices"])

if st.button("🧠 Generate AI Stock Thesis (LiteLLM + Filing RAG)", type="primary"):
    exp = generate_stock_explanation(selected)
    st.info(exp["thesis"])
    st.caption(f"Engine: `{exp['engine']}` • Citations: {', '.join(exp['citations'])}")

st.divider()
st.subheader("💬 Financial Filing RAG Q&A")
q = st.text_input("Ask about margins, cloud growth, capex, or risk factors across covered filings:")
if q:
    ans = query_financial_rag(q, symbol=selected)
    st.markdown(ans["answer"])
    st.caption(f"Citations: {', '.join(ans['citations'])} • Engine: `{ans['engine']}`")
