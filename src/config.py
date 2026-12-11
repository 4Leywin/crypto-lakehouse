"""
Configuración centralizada del Crypto Lakehouse.

Lee valores de variables de entorno con sensatos defaults. Permite operar
el pipeline sin tocar código: monedas, API, rutas, umbrales de calidad y
configuración de la capa Gold son ajustables desde el entorno.
"""

import os
from pathlib import Path
from typing import List

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - yaml opcional si no se usa settings.yaml
    yaml = None

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Rutas del lakehouse (medallion)
# ---------------------------------------------------------------------------
BRONZE_DIR = Path(os.getenv("CRYPTO_BRONZE_DIR", PROJECT_ROOT / "data" / "bronze"))
SILVER_DIR = Path(os.getenv("CRYPTO_SILVER_DIR", PROJECT_ROOT / "data" / "silver"))
GOLD_DIR = Path(os.getenv("CRYPTO_GOLD_DIR", PROJECT_ROOT / "data" / "gold"))
GOLD_PARQUET = GOLD_DIR / "gold_market_snapshot.parquet"
GOLD_DB = GOLD_DIR / "analytics.duckdb"

# ---------------------------------------------------------------------------
# API de CoinGecko
# ---------------------------------------------------------------------------
API_BASE_URL = os.getenv("CRYPTO_API_BASE_URL", "https://api.coingecko.com/api/v3")
API_COINS_MARKETS_ENDPOINT = f"{API_BASE_URL}/coins/markets"
API_MARKET_CHART_ENDPOINT = f"{API_BASE_URL}/coins/{{coin_id}}/market_chart"

DEFAULT_COINS: List[str] = [
    "bitcoin",
    "ethereum",
    "solana",
    "cardano",
    "polkadot",
]

COINS: List[str] = [
    c.strip() for c in os.getenv("CRYPTO_COINS", ",".join(DEFAULT_COINS)).split(",") if c.strip()
]

VS_CURRENCY = os.getenv("CRYPTO_VS_CURRENCY", "usd")
HISTORICAL_DAYS = int(os.getenv("CRYPTO_HISTORICAL_DAYS", "30"))

# ---------------------------------------------------------------------------
# Umbrales de calidad de datos
# ---------------------------------------------------------------------------
QUALITY_MAX_NULL_PCT = float(os.getenv("CRYPTO_QUALITY_MAX_NULL_PCT", "0.05"))
QUALITY_MIN_PRICE = float(os.getenv("CRYPTO_QUALITY_MIN_PRICE", "0.0"))
QUALITY_MAX_PRICE_CHANGE_PCT = float(os.getenv("CRYPTO_QUALITY_MAX_PRICE_CHANGE_PCT", "50.0"))

# ---------------------------------------------------------------------------
# Configuración opcional desde settings.yaml (si existe)
# ---------------------------------------------------------------------------
SETTINGS_PATH = PROJECT_ROOT / "settings.yaml"


def load_settings() -> dict:
    """Carga settings.yaml si existe, devuelve dict vacío en caso contrario."""
    if SETTINGS_PATH.exists() and yaml is not None:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}
