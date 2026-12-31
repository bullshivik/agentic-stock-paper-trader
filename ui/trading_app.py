"""Streamlit Interface 2 of 2: Paper-Trading Order Book (Market/Limit/Stop-Loss), Tick Sim & Cooldown Guardrail."""
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_snapshots
from src.wallet_engine import PaperTradingSimulator

st.set_page_config(page_title="QuantPulse Execution Simulator", page_icon="💼", layout="wide")
st.title("💼 QuantPulse — Order-Book Simulator & Wallet Safety Controls")

if "sim" not in st.session_state:
    st.session_state.sim = PaperTradingSimulator()

sim: PaperTradingSimulator = st.session_state.sim
snap = sim.snapshot()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Net Liquidation", f"${snap['total_equity']:,.2f}", f"{snap['net_pnl']:+,.2f}")
k2.metric("Cash Buying Power", f"${snap['cash']:,.2f}")
k3.metric("Unrealized P&L", f"${snap['unrealized_pnl']:+,.2f}")
k4.metric("Realized P&L", f"${snap['realized_pnl']:+,.2f}")

c_ord, c_sim = st.columns([2, 1])
with c_ord:
    sym = st.selectbox("Symbol", [s["symbol"] for s in load_snapshots()])
    otype = st.selectbox("Order Type", ["MARKET", "LIMIT", "STOP_LOSS"])
    side = st.radio("Side", ["BUY", "SELL"], horizontal=True)
    qty = st.number_input("Shares", min_value=1, value=15, step=1)
    trig = st.number_input("Trigger Price ($)", min_value=0.01, value=float(sim.get_book_quote(sym)["price"]), step=0.5) if otype != "MARKET" else None
    if st.button(f"Submit {otype} {side}", type="primary"):
        try:
            sim.submit_order(sym, side, int(qty), otype, trig)
            st.rerun()
        except Exception as e:
            st.error(str(e))

with c_sim:
    if st.button("▶ Step +1 Market Tick"):
        sim.step_market_simulation()
        st.rerun()
    if st.button("🔄 Attempt Wallet Reset ($100k)"):
        try:
            sim.reset_wallet()
            st.rerun()
        except PermissionError as e:
            st.warning(str(e))

st.subheader("Open Holdings")
st.dataframe(snap["holdings"], use_container_width=True)
st.subheader("Working Limit / Stop-Loss Orders")
st.dataframe(snap["working_orders"], use_container_width=True)
st.subheader("Filled Trades")
st.dataframe(snap["trades"], use_container_width=True)
