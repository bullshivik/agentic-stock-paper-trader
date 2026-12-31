# 📈 Agentic Stock AI — Research RAG & Paper-Trading Platform

[![Live Interactive Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-4f46e5?style=for-the-badge&logo=github)](https://bullshivik.github.io/agentic-stock-paper-trader/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)

> **Live Interactive Browser Studio (Zero Install / Zero Keys Required):**  
> **https://bullshivik.github.io/agentic-stock-paper-trader/**

A production-oriented **stock analysis, cited financial-filing RAG, and virtual paper-trading platform** with a **FastAPI** backend (`src/app.py`) and **two dedicated Streamlit interfaces** separating equity research (`ui/research_app.py`) from trade execution (`ui/trading_app.py`).

## Key Capabilities
- **Dual-UI Architecture:** Separates AI stock research, 5d/20d SMA baseline forecasting, and filing Q&A from live order execution to reduce cognitive noise.
- **Cited Financial Filing RAG + LLM Explanations (`src/rag_analyst.py`):** Synthesizes equity theses and filing answers via **OpenAI / LiteLLM** with **Langfuse `@observe`** hooks (plus deterministic zero-key fallback).
- **Market & Forecast Service (`src/market_service.py`):** Optional live **Alpha Vantage** quotes with bundled market snapshots and baseline SMA/momentum projections.
- **Wallet Cooldown Safety Guardrail (`src/wallet_engine.py`):** Tracks `$100,000` virtual cash, weighted-average cost basis, trade history, and live P&L while enforcing a **24-hour cooldown lock** against impulsive manual balance resets.

## Quickstart
```bash
pip install -r requirements.txt

# 1. Start FastAPI Backend (http://127.0.0.1:8020)
uvicorn src.app:app --host 127.0.0.1 --port 8020

# 2. Launch Research UI (8501) or Paper-Trading Desk UI (8502)
streamlit run ui/research_app.py --server.port 8501
streamlit run ui/trading_app.py --server.port 8502

# 3. Run Automated Tests
pytest -v
```
