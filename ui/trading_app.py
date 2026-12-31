"""Streamlit Interface 2 of 2: Virtual Paper-Trading Desk, Live P&L & Wallet Cooldown Guardrail."""
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_snapshots, get_stock_quote
from src.wallet_engine import PaperTradingWallet

st.set_page_config(page_title="Paper-Trading Execution Desk", page_icon="💼", layout="wide")
st.title("💼 Paper-Trading Execution Desk & Wallet Safety Controls")

if "wallet" not in st.session_state:
    st.session_state.wallet = PaperTradingWallet()

wallet: PaperTradingWallet = st.session_state.wallet
snap = wallet.snapshot()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Equity", f"${snap['total_equity']:,.2f}", f"{snap['net_pnl']:+,.2f}")
k2.metric("Available Cash", f"${snap['cash']:,.2f}")
k3.metric("Unrealized P&L", f"${snap['unrealized_pnl']:+,.2f}")
k4.metric("Realized P&L", f"${snap['realized_pnl']:+,.2f}")

col_ord, col_safe = st.columns([2, 1])
with col_ord:
    st.subheader("Submit Paper Order")
    symbols = [s["symbol"] for s in load_snapshots()]
    sym = st.selectbox("Ticker", symbols)
    q = get_stock_quote(sym)
    side = st.radio("Side", ["BUY", "SELL"], horizontal=True)
    qty = st.number_input("Shares", min_value=1, value=10, step=1)
    if st.button(f"Execute {side} ({qty} {sym} @ ${q['price']:.2f})", type="primary"):
        try:
            wallet.execute_order(sym, side, int(qty))
            st.rerun()
        except Exception as e:
            st.error(str(e))

with col_safe:
    st.subheader("🛡️ Wallet Safety Guardrail")
    st.caption("24-hour cooldown prevents impulsive virtual-fund resets after losing trades.")
    if st.button("Reset Virtual Wallet ($100,000)"):
        try:
            wallet.reset_wallet()
            st.success("Wallet reset completed.")
            st.rerun()
        except PermissionError as e:
            st.warning(str(e))

st.divider()
st.subheader("Open Holdings")
st.dataframe(snap["holdings"], use_container_width=True)
st.subheader("Trade History")
st.dataframe(snap["trades"], use_container_width=True)
