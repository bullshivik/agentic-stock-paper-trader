# 📈 QuantPulse Terminal — 10-Year Market Trend Analyzer & Paper-Trading Simulator

[![Live Dark-Terminal Demo](https://img.shields.io/badge/Live_Terminal_UI-GitHub_Pages-06b6d4?style=for-the-badge&logo=github)](https://bullshivik.github.io/agentic-stock-paper-trader/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

> **Launch the Live Obsidian Trading Terminal (Zero Install / Zero Keys Required):**  
> **https://bullshivik.github.io/agentic-stock-paper-trader/**

**QuantPulse (`Agentic Stock AI — Paper Trading`)** combines **10-year verified exchange history (`Yahoo Finance NASDAQ / NYSE`)**, **AI Bull / Base / Bear scenario modeling**, **plain-English market term & trend explanations (`LiteLLM` + `Langfuse`)**, and a **realistic order-book paper-trading simulator** (`Market`, `Limit`, and `Stop-Loss` orders with Bid/Ask spread, `5 bps` slippage, `$1` commission, concentration risk alerts, volatility-calibrated live tick simulation, and a **24-hour wallet reset cooldown guardrail**).

## Key Capabilities
1. **Verified 10-Year + Daily Market Data (`scripts/fetch_verified_market_data.py`):** Pulls 10-year monthly (`2017–2026`) and 1-year daily OHLCV bars from Yahoo Finance across `NVDA`, `MSFT`, `AAPL`, `AMZN`, `GOOGL`, `JPM`, and `SPY` with explicit `"As of <Timestamp UTC>"` provenance, `10Y CAGR`, `10Y Max Drawdown`, `Annualized Volatility`, `RSI-14`, and `SMA-50 / SMA-200` Golden/Death Cross detection.
2. **AI Scenario & Market Terminology Analyst (`src/rag_analyst.py`):** Uses **LiteLLM** + **Langfuse `@observe`** hooks to synthesize 12-month **Best-Case (Bull) / Base / Worst-Case (Bear)** targets and explain market concepts (*CAGR, Drawdown, RSI, Golden Cross, Slippage, Stop-Loss*) using live ticker metrics and SEC/earnings filing briefs.
3. **Realistic Market & Order-Book Simulation (`src/wallet_engine.py`):** Supports `Market`, `Limit`, and `Stop-Loss` working orders, Bid/Ask spread + `bps` slippage + commission modeling, live GBM volatility ticks (`▶️ Start Live Market Sim` + `±3%` shock tests), `>30%` single-stock concentration warnings, and a **24-hour Cooldown Wallet Reset Guardrail**.
