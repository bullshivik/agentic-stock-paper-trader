import argparse
import json
import os
import sys
from pathlib import Path

os.environ["TRADER_OFFLINE_MODE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_snapshots, get_stock_quote, compute_baseline_forecast
from src.rag_analyst import load_briefs, generate_stock_explanation


def build_bundle() -> dict:
    stocks = []
    for s in load_snapshots():
        sym = s["symbol"]
        q = get_stock_quote(sym)
        fc = compute_baseline_forecast(sym)
        exp = generate_stock_explanation(sym)
        stocks.append({**q, "forecast": fc, "explanation": exp})
    return {
        "initial_cash": 100000.0,
        "cooldown_hours": 24,
        "default_watchlist": ["NVDA", "MSFT", "AAPL"],
        "stocks": stocks,
        "briefs": load_briefs(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    out = ROOT / "docs" / "demo-data.json"
    text = json.dumps(build_bundle(), indent=2) + "\n"
    if args.check:
        assert out.exists() and out.read_text(encoding="utf-8") == text, "docs/demo-data.json out of sync!"
        print("docs/demo-data.json verified up-to-date.")
        return
    out.write_text(text, encoding="utf-8")
    print(f"Exported {out}")


if __name__ == "__main__":
    main()
