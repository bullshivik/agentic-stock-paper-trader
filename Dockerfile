FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

EXPOSE 8020 8501 8502

CMD ["sh", "-c", "uvicorn src.app:app --host 0.0.0.0 --port 8020 & streamlit run ui/research_app.py --server.address 0.0.0.0 --server.port 8501 & streamlit run ui/trading_app.py --server.address 0.0.0.0 --server.port 8502"]
