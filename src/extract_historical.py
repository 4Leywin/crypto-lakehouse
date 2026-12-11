"""
Ingesta de datos históricos de precios (series de tiempo) hacia la capa Bronze.

Consulta el endpoint /coins/{id}/market_chart de CoinGecko para obtener los
últimos N días de precios, volumen y market cap. Cada consulta genera un JSON
crudo particionado por moneda y fecha de carga, listo para ser curado en Silver.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from .config import API_MARKET_CHART_ENDPOINT, BRONZE_DIR, COINS, HISTORICAL_DAYS, VS_CURRENCY

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Extract-Historical) %(message)s",
)

API_BASE_URL = API_MARKET_CHART_ENDPOINT.split("/coins/{coin_id}")[0]


def fetch_market_chart(coin_id: str, days: int) -> dict[str, Any]:
    """Obtiene precios, market caps y volumes de los últimos `days` días."""
    url = API_BASE_URL / f"coins/{coin_id}/market_chart"
    params = {"vs_currency": VS_CURRENCY, "days": days, "interval": "daily"}
    headers = {"User-Agent": "CryptoLakehousePipeline/1.0"}

    logging.info("Obteniendo historial de %s (%s días)...", coin_id, days)
    response = requests.get(str(url), params=params, headers=headers, timeout=15)
    response.raise_for_status()
    return response.json()


def save_historical_payload(coin_id: str, data: dict[str, Any]) -> Path:
    """Persiste el historial crudo particionado por moneda y fecha de carga."""
    now = datetime.now(timezone.utc)
    date_partition = now.strftime("%Y-%m-%d")
    timestamp_str = now.strftime("%Y%m%dT%H%M%SZ")

    output_dir = BRONZE_DIR / f"load_date={date_partition}" / f"coin_id={coin_id}"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"market_chart_{timestamp_str}.json"

    payload = {
        "metadata": {
            "extracted_at_utc": now.isoformat(),
            "source": "coingecko_market_chart",
            "coin_id": coin_id,
            "days": HISTORICAL_DAYS,
            "record_count": len(data.get("prices", [])),
        },
        "records": data,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    logging.info("Historial guardado en: %s", output_path)
    return output_path


def run_historical_extraction(coin_ids: list[str] | None = None, days: int = HISTORICAL_DAYS) -> list[Path]:
    """Ejecuta la extracción histórica para una lista de monedas."""
    coins = coin_ids or COINS
    saved_paths: list[Path] = []
    for coin in coins:
        try:
            data = fetch_market_chart(coin, days)
            path = save_historical_payload(coin, data)
            saved_paths.append(path)
        except Exception as exc:  # pragma: no cover - errores de red/5xx
            logging.error("Fallo extrayendo historial de %s: %s", coin, exc)
    return saved_paths


if __name__ == "__main__":
    try:
        run_historical_extraction()
    except Exception as exc:
        logging.critical("Fallo crítico en la ingesta histórica: %s", exc)
        raise SystemExit(1)
