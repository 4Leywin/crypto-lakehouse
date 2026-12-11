FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CRYPTO_COINS="bitcoin,ethereum,solana,cardano,polkadot" \
    CRYPTO_VS_CURRENCY=usd \
    CRYPTO_HISTORICAL_DAYS=30

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY app.py ./
COPY settings.yaml ./

RUN mkdir -p data/bronze data/silver data/gold

CMD ["python", "-m", "src.cli", "pipeline"]
