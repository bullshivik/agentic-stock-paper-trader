import os
import time
from datetime import datetime, timezone
from typing import Dict, Any, List
from src.market_service import get_stock_quote

INITIAL_CASH = 100000.0
DEFAULT_COOLDOWN_SECONDS = int(os.getenv("WALLET_COOLDOWN_SECONDS", "86400"))


class PaperTradingWallet:
    """In-memory paper-trading ledger with weighted cost basis, live P&L, and cooldown-locked resets."""

    def __init__(self, initial_cash: float = INITIAL_CASH, cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS):
        self.initial_cash = float(initial_cash)
        self.cooldown_seconds = int(cooldown_seconds)
        self.cash: float = self.initial_cash
        self.positions: Dict[str, Dict[str, float]] = {}  # symbol -> {qty, avg_cost}
        self.realized_pnl: float = 0.0
        self.watchlist: List[str] = ["NVDA", "MSFT", "AAPL"]
        self.trades: List[Dict[str, Any]] = []
        self.last_wallet_reset_ts: float = time.time()

    def toggle_watchlist(self, symbol: str) -> List[str]:
        sym = symbol.upper().strip()
        get_stock_quote(sym)
        if sym in self.watchlist:
            self.watchlist.remove(sym)
        else:
            self.watchlist.append(sym)
        return list(self.watchlist)

    def execute_order(self, symbol: str, side: str, qty: int) -> Dict[str, Any]:
        if qty <= 0:
            raise ValueError("Order quantity must be a positive integer.")
        side_u = side.upper().strip()
        if side_u not in {"BUY", "SELL"}:
            raise ValueError("Order side must be BUY or SELL.")

        quote = get_stock_quote(symbol)
        sym = quote["symbol"]
        price = float(quote["price"])
        notional = round(price * qty, 2)

        if side_u == "BUY":
            if notional > self.cash:
                raise ValueError(f"Insufficient virtual cash: need ${notional:,.2f}, available ${self.cash:,.2f}.")
            pos = self.positions.get(sym, {"qty": 0, "avg_cost": 0.0})
            new_qty = pos["qty"] + qty
            new_avg = round(((pos["qty"] * pos["avg_cost"]) + notional) / new_qty, 4)
            self.positions[sym] = {"qty": new_qty, "avg_cost": new_avg}
            self.cash = round(self.cash - notional, 2)
            trade_pnl = 0.0
        else:
            pos = self.positions.get(sym)
            if not pos or pos["qty"] < qty:
                held = pos["qty"] if pos else 0
                raise ValueError(f"Insufficient shares of {sym}: trying to sell {qty}, holding {held}.")
            trade_pnl = round((price - pos["avg_cost"]) * qty, 2)
            self.realized_pnl = round(self.realized_pnl + trade_pnl, 2)
            remaining = pos["qty"] - qty
            if remaining == 0:
                del self.positions[sym]
            else:
                self.positions[sym]["qty"] = remaining
            self.cash = round(self.cash + notional, 2)

        record = {
            "id": f"TRD-{len(self.trades) + 1:04d}",
            "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
            "symbol": sym,
            "side": side_u,
            "qty": qty,
            "price": price,
            "notional": notional,
            "realized_pnl": trade_pnl,
        }
        self.trades.insert(0, record)
        return record

    def reset_wallet(self, now_ts: float = None) -> Dict[str, Any]:
        current = now_ts if now_ts is not None else time.time()
        elapsed = current - self.last_wallet_reset_ts
        if elapsed < self.cooldown_seconds:
            remaining_sec = int(self.cooldown_seconds - elapsed)
            hours = remaining_sec // 3600
            mins = (remaining_sec % 3600) // 60
            raise PermissionError(
                f"Wallet safety cooldown active: manual balance reset locked for {hours}h {mins}m to prevent impulsive resets."
            )
        self.cash = self.initial_cash
        self.positions.clear()
        self.realized_pnl = 0.0
        self.trades.clear()
        self.last_wallet_reset_ts = current
        return self.snapshot(now_ts=current)

    def snapshot(self, now_ts: float = None) -> Dict[str, Any]:
        current = now_ts if now_ts is not None else time.time()
        rem_sec = max(0, int(self.cooldown_seconds - (current - self.last_wallet_reset_ts)))
        holdings = []
        market_val = 0.0
        unrealized = 0.0
        for sym, pos in self.positions.items():
            q = get_stock_quote(sym)
            cur_p = float(q["price"])
            val = round(cur_p * pos["qty"], 2)
            upnl = round((cur_p - pos["avg_cost"]) * pos["qty"], 2)
            market_val += val
            unrealized += upnl
            holdings.append(
                {
                    "symbol": sym,
                    "qty": pos["qty"],
                    "avg_cost": round(pos["avg_cost"], 2),
                    "market_price": cur_p,
                    "market_value": val,
                    "unrealized_pnl": upnl,
                }
            )
        equity = round(self.cash + market_val, 2)
        return {
            "cash": round(self.cash, 2),
            "market_value": round(market_val, 2),
            "total_equity": equity,
            "unrealized_pnl": round(unrealized, 2),
            "realized_pnl": round(self.realized_pnl, 2),
            "net_pnl": round(equity - self.initial_cash, 2),
            "cooldown_remaining_seconds": rem_sec,
            "cooldown_locked": rem_sec > 0,
            "watchlist": list(self.watchlist),
            "holdings": holdings,
            "trades": list(self.trades[:25]),
        }
