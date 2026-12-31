"""Streamlit Interface 1 of 2: 10-Year Market Trend Research, AI Bull/Bear Scenarios & Term Explainer."""
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_snapshots, get_market_provenance, get_stock_quote, compute_baseline_forecast
from src.rag_analyst import generate_stock_explanation, explain_term_or_query_rag

st.set_page_config(page_title="QuantPulse Research & 10Y Scenarios", page_icon="📊", layout="wide")
prov = get_market_provenance()
st.title("📊 QuantPulse — 10-Year Stock Trend & AI Scenario Desk")
st.caption(f"Verified Data: **{prov['source_name']}** • As of **{prov['latest_market_as_of_utc']}**")

symbols = [s["symbol"] for s in load_snapshots()]
selected = st.selectbox("Select Ticker", symbols)

quote = get_stock_quote(selected)
fc = compute_baseline_forecast(selected)
scen = generate_stock_explanation(selected, quote, fc)

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"{quote['symbol']} Last", f"${quote['price']:.2f}", f"{quote['change_pct']:+.2f}%")
c2.metric("10Y CAGR", f"{quote['cagr_10y_pct']:+.1f}%")
c3.metric("10Y Max Drawdown", f"{quote['max_drawdown_10y_pct']:.1f}%")
c4.metric("RSI-14 / 1Y Vol", f"{quote['rsi_14']} / {quote['annual_volatility_pct']}%")

st.line_chart([m["close"] for m in quote["monthly_10y"]])

b1, b2, b3 = st.columns(3)
b1.success(scen["bull_narrative"])
b2.info(scen["base_narrative"])
b3.error(scen["bear_narrative"])

q = st.text_input("Ask AI to explain any market term (CAGR, RSI, Golden Cross, Stop-Loss) or filing driver:")
if q:
    ans = explain_term_or_query_rag(q, quote, fc)
    st.markdown(ans["answer"])
