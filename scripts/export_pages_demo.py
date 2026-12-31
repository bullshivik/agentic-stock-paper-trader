import argparse
import json
import os
import sys
from pathlib import Path

os.environ["TRADER_OFFLINE_MODE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.market_service import load_market_dataset, compute_baseline_forecast
from src.rag_analyst import load_briefs, generate_stock_explanation, MARKET_TERMS_GLOSSARY


def build_bundle() -> dict:
    ds = load_market_dataset()
    stocks_out = []
    for s in ds["stocks"]:
        sym = s["symbol"]
        fc = compute_baseline_forecast(sym)
        scen = generate_stock_explanation(sym, s, fc)
        stocks_out.append({**s, "forecast": fc, "ai_scenarios": scen})
    return {
        "source_name": ds["source_name"],
        "source_url": ds["source_url"],
        "fetched_at_utc": ds["fetched_at_utc"],
        "latest_market_as_of_utc": ds["latest_market_as_of_utc"],
        "initial_cash": 100000.0,
        "cooldown_hours": 24,
        "slippage_bps": 5,
        "commission_usd": 1.00,
        "stocks": stocks_out,
        "briefs": load_briefs(),
        "glossary": {k: {"title": v[0], "desc": v[1]} for k, v in MARKET_TERMS_GLOSSARY.items()},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    out = ROOT / "docs" / "demo-data.json"
    txt = json.dumps(build_bundle(), indent=2) + "\n"
    if args.check:
        assert out.exists() and out.read_text(encoding="utf-8") == txt, "docs/demo-data.json out of sync!"
        print("docs/demo-data.json verified up-to-date.")
        return
    out.write_text(txt, encoding="utf-8")
    print(f"Exported {len(json.loads(txt)['stocks'])} 10Y-verified stocks to {out}")


if __name__ == "__main__":
    main()
