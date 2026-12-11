"""
API REST de la capa Gold del Crypto Lakehouse.

Endpoints:
- GET /health              -> estado del servicio
- GET /snapshot            -> último snapshot completo (JSON)
- GET /coins/{symbol}      -> detalle de una moneda por símbolo
- GET /coins               -> listado de símbolos disponibles

Lee directamente el archivo Parquet de Gold con DuckDB (sin servidor de BD externo).
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import duckdb
import pandas as pd
from fastapi import FastAPI, HTTPException

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] (API) %(message)s")

GOLD_PARQUET_PATH = os.getenv(
    "CRYPTO_GOLD_PARQUET",
    str(Path(__file__).resolve().parents[1] / "data" / "gold" / "gold_market_snapshot.parquet"),
).replace("\\", "/")

app = FastAPI(title="Crypto Lakehouse Gold API", version="1.0.0")


def _query_gold(query: str) -> pd.DataFrame:
    if not Path(GOLD_PARQUET_PATH).exists():
        return pd.DataFrame()
    return duckdb.sql(query).df()


@app.get("/health")
def health() -> Dict[str, str]:
    exists = Path(GOLD_PARQUET_PATH).exists()
    return {"status": "ok" if exists else "gold_missing", "gold_parquet": GOLD_PARQUET_PATH}


@app.get("/snapshot", response_model=List[Dict[str, Any]])
def snapshot() -> List[Dict[str, Any]]:
    df = _query_gold(
        f"""
        SELECT
            market_cap_rank,
            symbol,
            name,
            price_usd,
            market_cap_usd,
            total_volume_usd,
            price_change_pct_24h,
            spread_24h_usd,
            intraday_volatility_pct,
            turnover_ratio,
            last_snapshot_time
        FROM read_parquet('{GOLD_PARQUET_PATH}')
        ORDER BY market_cap_rank ASC;
        """
    )
    if df.empty:
        raise HTTPException(status_code=404, detail="No hay datos de Gold disponibles")
    return df.to_dict(orient="records")


@app.get("/coins", response_model=List[str])
def coins() -> List[str]:
    df = _query_gold(f"SELECT DISTINCT symbol FROM read_parquet('{GOLD_PARQUET_PATH}') ORDER BY symbol ASC;")
    if df.empty:
        raise HTTPException(status_code=404, detail="No hay datos de Gold disponibles")
    return df["symbol"].tolist()


@app.get("/coins/{symbol}", response_model=Dict[str, Any])
def coin_detail(symbol: str) -> Dict[str, Any]:
    df = _query_gold(
        f"""
        SELECT *
        FROM read_parquet('{GOLD_PARQUET_PATH}')
        WHERE upper(symbol) = upper('{symbol}')
        ORDER BY market_cap_rank ASC
        LIMIT 1;
        """
    )
    if df.empty:
        raise HTTPException(status_code=404, detail=f"Moneda {symbol} no encontrada en Gold")
    return df.iloc[0].to_dict()
