"""
Realistic Paper-Trading & Market Simulation Engine:
- Market, Limit, and Stop-Loss orders + Working Order Queue
- Bid/Ask spread execution, configurable slippage (bps), and commission fees
- Volatility-calibrated live price tick simulation (GBM) triggering Limit / Stop-Loss orders
- Position concentration risk warnings & 24-hour Cooldown Wallet Reset Guardrail
"""
import os
import random
import time
from datetime import datetime, timezone
from typing import Dict, Any, List
from src.market_service import load_snapshots

INITIAL_CASH = 100000.0
DEFAULT_COOLDOWN_SECONDS = int(os.getenv("WALLET_COOLDOWN_SECONDS", "86400"))


class PaperTradingSimulator:
    def __init__(
        self,
        initial_cash: float = INITIAL_CASH,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        slippage_bps: float = 5.0,
        commission_per_trade: float = 1.00,
    ):
        self.initial_cash = float(initial_cash)
        self.cooldown_seconds = int(cooldown_seconds)
        self.slippage_bps = float(slippage_bps)
        self.commission_per_trade = float(commission_per_trade)

        self.cash: float = self.initial_cash
        self.positions: Dict[str, Dict[str, float]] = {}  # sym -> {qty, avg_cost}
        self.working_orders: List[Dict[str, Any]] = []    # pending LIMIT / STOP_LOSS orders
        self.trades: List[Dict[str, Any]] = []
        self.realized_pnl: float = 0.0
        self.total_fees_paid: float = 0.0
        self.winning_sells: int = 0
        self.total_sells: int = 0
        self.watchlist: List[str] = ["NVDA", "MSFT", "AAPL", "SPY"]
        self.last_wallet_reset_ts: float = time.time()
        self.sim_ticks: int = 0

        # Mutable live market book initialized from verified Yahoo Finance prices
        self.live_book: Dict[str, Dict[str, Any]] = {}
        self._init_book()

    def _init_book(self):
        self.live_book = {}
        for s in load_snapshots():
            self.live_book[s["symbol"]] = {
                "symbol": s["symbol"],
                "name": s["name"],
                "price": float(s["price"]),
                "bid": float(s["bid"]),
                "ask": float(s["ask"]),
                "prev_close": float(s["prev_close"]),
                "annual_volatility_pct": float(s["annual_volatility_pct"]),
                "as_of_utc": s["as_of_utc"],
            }

    def get_book_quote(self, symbol: str) -> Dict[str, Any]:
        sym = symbol.upper().strip()
        if sym not in self.live_book:
            raise KeyError(f"Unsupported ticker '{sym}'")
        q = dict(self.live_book[sym])
        chg = round(q["price"] - q["prev_close"], 2)
        q["change"] = chg
        q["change_pct"] = round((chg / q["prev_close"]) * 100.0, 2) if q["prev_close"] else 0.0
        return q

    def submit_order(
        self,
        symbol: str,
        side: str,
        qty: int,
        order_type: str = "MARKET",
        trigger_price: float = None,
    ) -> Dict[str, Any]:
        if qty <= 0:
            raise ValueError("Order quantity must be a positive integer.")
        side_u = side.upper().strip()
        otype = order_type.upper().strip()
        if side_u not in {"BUY", "SELL"}:
            raise ValueError("Side must be BUY or SELL.")
        if otype not in {"MARKET", "LIMIT", "STOP_LOSS"}:
            raise ValueError("order_type must be MARKET, LIMIT, or STOP_LOSS.")

        q = self.get_book_quote(symbol)
        sym = q["symbol"]

        if otype in {"LIMIT", "STOP_LOSS"}:
            if trigger_price is None or trigger_price <= 0:
                raise ValueError(f"{otype} order requires a positive trigger_price.")
            if side_u == "SELL":
                held = self.positions.get(sym, {}).get("qty", 0)
                if held < qty:
                    raise ValueError(f"Cannot place {otype} SELL for {qty} {sym} (holding {held}).")
            # Check if immediately marketable
            if otype == "LIMIT" and ((side_u == "BUY" and q["ask"] <= trigger_price) or (side_u == "SELL" and q["bid"] >= trigger_price)):
                return self._fill_order(sym, side_u, qty, otype, q)
            if otype == "STOP_LOSS" and side_u == "SELL" and q["bid"] <= trigger_price:
                return self._fill_order(sym, side_u, qty, otype, q)

            wo = {
                "order_id": f"ORD-{len(self.working_orders) + len(self.trades) + 1:04d}",
                "created_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
                "symbol": sym,
                "side": side_u,
                "order_type": otype,
                "qty": qty,
                "trigger_price": round(float(trigger_price), 2),
                "status": "WORKING",
            }
            self.working_orders.insert(0, wo)
            return wo

        return self._fill_order(sym, side_u, qty, "MARKET", q)

    def _fill_order(self, sym: str, side_u: str, qty: int, otype: str, q: Dict[str, Any]) -> Dict[str, Any]:
        slip_mult = self.slippage_bps / 10000.0
        if side_u == "BUY":
            exec_price = round(q["ask"] * (1.0 + slip_mult), 2)
            gross = round(exec_price * qty, 2)
            total_cost = round(gross + self.commission_per_trade, 2)
            if total_cost > self.cash:
                raise ValueError(f"Insufficient buying power: need ${total_cost:,.2f} (incl. fee), available ${self.cash:,.2f}.")
            pos = self.positions.get(sym, {"qty": 0, "avg_cost": 0.0})
            new_qty = pos["qty"] + qty
            new_avg = round(((pos["qty"] * pos["avg_cost"]) + gross) / new_qty, 4)
            self.positions[sym] = {"qty": new_qty, "avg_cost": new_avg}
            self.cash = round(self.cash - total_cost, 2)
            realized = 0.0
        else:
            pos = self.positions.get(sym)
            if not pos or pos["qty"] < qty:
                held = pos["qty"] if pos else 0
                raise ValueError(f"Insufficient shares of {sym}: trying to sell {qty}, holding {held}.")
            exec_price = round(q["bid"] * (1.0 - slip_mult), 2)
            gross = round(exec_price * qty, 2)
            net_proceeds = round(gross - self.commission_per_trade, 2)
            realized = round((exec_price - pos["avg_cost"]) * qty - self.commission_per_trade, 2)
            self.realized_pnl = round(self.realized_pnl + realized, 2)
            self.total_sells += 1
            if realized > 0:
                self.winning_sells += 1
            if pos["qty"] == qty:
                del self.positions[sym]
            else:
                self.positions[sym]["qty"] -= qty
            self.cash = round(self.cash + net_proceeds, 2)

        self.total_fees_paid = round(self.total_fees_paid + self.commission_per_trade, 2)
        rec = {
            "id": f"TRD-{len(self.trades) + 1:04d}",
            "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
            "symbol": sym,
            "side": side_u,
            "order_type": otype,
            "qty": qty,
            "price": exec_price,
            "fee": self.commission_per_trade,
            "notional": gross,
            "realized_pnl": realized,
            "status": "FILLED",
        }
        self.trades.insert(0, rec)
        return rec

    def cancel_working_order(self, order_id: str) -> bool:
        before = len(self.working_orders)
        self.working_orders = [o for o in self.working_orders if o["order_id"] != order_id]
        return len(self.working_orders) < before

    def step_market_simulation(self, shock_pct: float = None, seed: int = None) -> Dict[str, Any]:
        """Advances simulated market quotes by 1 trading session/tick and evaluates working Limit/Stop orders."""
        rng = random.Random(seed) if seed is not None else random
        self.sim_ticks += 1
        triggered = []

        for sym, b in self.live_book.items():
            daily_sigma = (b["annual_volatility_pct"] / 100.0) / (252.0 ** 0.5)
            pct_move = (shock_pct / 100.0) if shock_pct is not None else rng.gauss(0.0004, daily_sigma * 0.65)
            new_p = max(1.0, round(b["price"] * (1.0 + pct_move), 2))
            half_sp = max(0.01, round(new_p * 0.00015, 2))
            b["price"] = new_p
            b["bid"] = round(new_p - half_sp, 2)
            b["ask"] = round(new_p + half_sp, 2)

        remaining_orders = []
        for wo in self.working_orders:
            q = self.get_book_quote(wo["symbol"])
            should_fill = False
            if wo["order_type"] == "LIMIT":
                if wo["side"] == "BUY" and q["ask"] <= wo["trigger_price"]:
                    should_fill = True
                elif wo["side"] == "SELL" and q["bid"] >= wo["trigger_price"]:
                    should_fill = True
            elif wo["order_type"] == "STOP_LOSS":
                if wo["side"] == "SELL" and q["bid"] <= wo["trigger_price"]:
                    should_fill = True

            if should_fill:
                try:
                    fill = self._fill_order(wo["symbol"], wo["side"], wo["qty"], wo["order_type"], q)
                    triggered.append(fill)
                except ValueError:
                    remaining_orders.append(wo)
            else:
                remaining_orders.append(wo)

        self.working_orders = remaining_orders
        return {"sim_ticks": self.sim_ticks, "triggered_fills": triggered, "portfolio": self.snapshot()}

    def reset_wallet(self, now_ts: float = None) -> Dict[str, Any]:
        current = now_ts if now_ts is not None else time.time()
        elapsed = current - self.last_wallet_reset_ts
        if elapsed < self.cooldown_seconds:
            rem = int(self.cooldown_seconds - elapsed)
            raise PermissionError(
                f"Wallet safety cooldown active: manual balance reset locked for {rem // 3600}h {(rem % 3600) // 60}m."
            )
        self.cash = self.initial_cash
        self.positions.clear()
        self.working_orders.clear()
        self.trades.clear()
        self.realized_pnl = 0.0
        self.total_fees_paid = 0.0
        self.winning_sells = 0
        self.total_sells = 0
        self.sim_ticks = 0
        self._init_book()
        self.last_wallet_reset_ts = current
        return self.snapshot(now_ts=current)

    def snapshot(self, now_ts: float = None) -> Dict[str, Any]:
        current = now_ts if now_ts is not None else time.time()
        rem_sec = max(0, int(self.cooldown_seconds - (current - self.last_wallet_reset_ts)))
        holdings = []
        market_val = 0.0
        unrealized = 0.0
        for sym, pos in self.positions.items():
            q = self.get_book_quote(sym)
            val = round(q["price"] * pos["qty"], 2)
            upnl = round((q["price"] - pos["avg_cost"]) * pos["qty"], 2)
            market_val += val
            unrealized += upnl
            holdings.append(
                {
                    "symbol": sym,
                    "qty": pos["qty"],
                    "avg_cost": round(pos["avg_cost"], 2),
                    "market_price": q["price"],
                    "market_value": val,
                    "unrealized_pnl": upnl,
                }
            )
        equity = round(self.cash + market_val, 2)
        risk_warnings = []
        for h in holdings:
            weight_pct = round((h["market_value"] / equity) * 100.0, 1) if equity > 0 else 0.0
            h["weight_pct"] = weight_pct
            if weight_pct > 30.0:
                risk_warnings.append(f"Concentration alert: {h['symbol']} is {weight_pct}% of portfolio (>30% threshold).")

        win_rate = round((self.winning_sells / self.total_sells) * 100.0, 1) if self.total_sells > 0 else None
        return {
            "cash": round(self.cash, 2),
            "market_value": round(market_val, 2),
            "total_equity": equity,
            "invested_pct": round((market_val / equity) * 100.0, 1) if equity > 0 else 0.0,
            "unrealized_pnl": round(unrealized, 2),
            "realized_pnl": round(self.realized_pnl, 2),
            "net_pnl": round(equity - self.initial_cash, 2),
            "total_fees_paid": self.total_fees_paid,
            "win_rate_pct": win_rate,
            "sim_ticks": self.sim_ticks,
            "cooldown_remaining_seconds": rem_sec,
            "cooldown_locked": rem_sec > 0,
            "risk_warnings": risk_warnings,
            "watchlist": list(self.watchlist),
            "holdings": holdings,
            "working_orders": list(self.working_orders),
            "trades": list(self.trades[:30]),
        }
