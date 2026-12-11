"""Data extraction module for Crypto Lakehouse Bronze layer."""

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List

import requests
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from .config import API_COINS_MARKETS_ENDPOINT, BRONZE_DIR, COINS, VS_CURRENCY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def _is_transient_error(exception: BaseException) -> bool:
    """Return True if exception is a transient network error or retryable HTTP status."""
    if isinstance(exception, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)):
        return True
    if isinstance(exception, requests.exceptions.HTTPError):
        response = getattr(exception, "response", None)
        if response is not None and response.status_code in {429, 500, 502, 503, 504}:
            return True
    return False


@retry(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, min=4, max=30),
    retry=retry_if_exception(_is_transient_error),
    reraise=True,
)
def fetch_crypto_markets(coin_ids: List[str] | None = None) -> list[dict[str, Any]]:
    """Fetch current market data for target coins from CoinGecko API."""
    ids = ",".join(coin_ids or COINS)
    params = {
        "vs_currency": VS_CURRENCY,
        "ids": ids,
        "order": "market_cap_desc",
        "per_page": 50,
        "page": 1,
        "sparkline": "false",
        "price_change_percentage": "24h",
    }
    headers = {"User-Agent": "CryptoLakehousePipeline/1.0"}

    logging.info("Solicitando datos a CoinGecko para %s...", ids)
    response = requests.get(API_COINS_MARKETS_ENDPOINT, params=params, headers=headers, timeout=10)
    response.raise_for_status()
    return response.json()


def save_raw_payload(data: list[dict[str, Any]]) -> Path:
    """Persist raw API payload partitioned by UTC date in the Bronze layer."""
    now = datetime.now(timezone.utc)
    date_partition = now.strftime("%Y-%m-%d")
    timestamp_str = now.strftime("%Y%m%dT%H%M%SZ")

    output_dir = BRONZE_DIR / f"load_date={date_partition}"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"markets_{timestamp_str}.json"

    payload = {
        "metadata": {
            "extracted_at_utc": now.isoformat(),
            "source": "coingecko_api",
            "record_count": len(data),
        },
        "records": data,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    logging.info(f"Datos crudos guardados exitosamente en: {output_path}")
    return output_path


def run_extraction() -> None:
    """Ejecuta la extracción completa de la capa Bronze."""
    try:
        raw_data = fetch_crypto_markets()
        save_raw_payload(raw_data)
    except Exception as e:
        logging.error(f"Fallo en la ingesta: {e}")
        sys.exit(1)


if __name__ == "__main__":
    run_extraction()
