"""
src/transform_silver.py
=======================

Capa Silver del Data Lakehouse Cripto (arquitectura medallion).

Este módulo se encarga de leer los archivos JSON crudos persistidos en la capa
Bronce (data/bronze/), curarlos, estandarizar su esquema, castear tipos,
normalizar textos y fechas, eliminar duplicados y persistir el resultado en
formato Apache Parquet particionado por moneda en data/silver/.

Flujo general:
    Bronce (JSON crudos) -> carga y aplanado -> curado (tipos + dedup) ->
    Silver (Parquet particionado por coin_id)

El módulo acepta dos tipos de archivos Bronze:
1. Extracción actual de mercados (coins/markets): records es una lista de
   objetos con precio, market cap, volumen, etc.
2. Ingesta histórica de market_chart: records es un diccionario con arrays
   prices, market_caps y total_volumes (series de tiempo).

Dependencias requeridas (ver requirements.txt):
    - pandas>=2.2.0
    - pyarrow>=15.0.0

Uso:
    $ python -m src.transform_silver

Autor: Crypto Lakehouse
Licencia: MIT
"""

import os
import glob
import json
import logging
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Configuración de logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Silver) %(message)s"
)

# ---------------------------------------------------------------------------
# Rutas de directorio
# ---------------------------------------------------------------------------
BRONZE_DIR = os.path.join("data", "bronze")
SILVER_DIR = os.path.join("data", "silver")

# ---------------------------------------------------------------------------
# Esquema analítico estandarizado
# ---------------------------------------------------------------------------
COLUMN_MAPPING = {
    "id": "coin_id",
    "symbol": "symbol",
    "name": "name",
    "current_price": "price_usd",
    "market_cap": "market_cap_usd",
    "market_cap_rank": "market_cap_rank",
    "total_volume": "total_volume_usd",
    "high_24h": "high_24h_usd",
    "low_24h": "low_24h_usd",
    "price_change_24h": "price_change_24h_usd",
    "price_change_percentage_24h": "price_change_pct_24h",
    "last_updated": "api_last_updated",
}

NUMERIC_FLOAT_COLS = [
    "price_usd",
    "market_cap_usd",
    "total_volume_usd",
    "high_24h_usd",
    "low_24h_usd",
    "price_change_24h_usd",
    "price_change_pct_24h",
]

# Mapeo de coin_id a symbol/name para archivos de historial que no traen
# esos campos a nivel de registro.
COIN_META = {
    "bitcoin": {"symbol": "btc", "name": "Bitcoin"},
    "ethereum": {"symbol": "eth", "name": "Ethereum"},
    "solana": {"symbol": "sol", "name": "Solana"},
    "cardano": {"symbol": "ada", "name": "Cardano"},
    "polkadot": {"symbol": "dot", "name": "Polkadot"},
}


def _flatten_market_chart(metadata: dict, records: dict) -> list[dict]:
    """
    Aplana un archivo de historial de market_chart a filas individuales.

    Estructura de entrada:
        records = {
            "prices": [[ts_ms, price], ...],
            "market_caps": [[ts_ms, cap], ...],
            "total_volumes": [[ts_ms, volume], ...]
        }

    Retorna una lista de diccionarios con columnas alineadas al esquema Silver.
    """
    coin_id = metadata.get("coin_id", "unknown")
    meta = COIN_META.get(coin_id, {})
    symbol = meta.get("symbol", coin_id.upper())
    name = meta.get("name", coin_id.title())

    prices = records.get("prices", [])
    market_caps = records.get("market_caps", [])
    volumes = records.get("total_volumes", [])

    # Construir mapa timestamp -> valor para market_caps y volumes
    cap_map = {int(ts): val for ts, val in market_caps}
    vol_map = {int(ts): val for ts, val in volumes}

    rows = []
    for ts_ms, price in prices:
        ts_s = int(ts_ms) / 1000.0
        rows.append({
            "id": coin_id,
            "symbol": symbol,
            "name": name,
            "current_price": price,
            "market_cap": cap_map.get(int(ts_ms)),
            "total_volume": vol_map.get(int(ts_ms)),
            "last_updated": pd.to_datetime(ts_s, unit="s", utc=True).isoformat(),
            "extracted_at_utc": metadata.get("extracted_at_utc"),
            "data_source": metadata.get("source", "coingecko_market_chart"),
        })
    return rows


def load_bronze_payloads() -> pd.DataFrame:
    """
    Lee recursivamente todos los archivos JSON crudos de la capa Bronze y los
    aplana en un único DataFrame.

    Soporta dos formatos:
    - Extracción actual (coins/markets): records es lista de objetos.
    - Ingesta histórica (market_chart): records es dict con series de tiempo.

    Returns
    -------
    pd.DataFrame
        DataFrame con los registros crudos de la capa Bronze, incluyendo
        las columnas de trazabilidad extracted_at_utc y data_source.

    Raises
    ------
    FileNotFoundError
        Si no hay archivos JSON en BRONZE_DIR.
    ValueError
        Si existen archivos pero ninguno contiene registros válidos.
    """
    pattern = os.path.join(BRONZE_DIR, "**", "*.json")
    json_files = sorted(glob.glob(pattern, recursive=True))

    if not json_files:
        raise FileNotFoundError(
            f"No se encontraron archivos JSON en '{BRONZE_DIR}'. "
            f"Ejecuta 'python -m src.cli pipeline' primero."
        )

    flattened_rows = []
    for file_path in json_files:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                payload = json.load(f)

            metadata = payload.get("metadata", {})
            extracted_at = metadata.get("extracted_at_utc")
            source = metadata.get("source", "unknown")
            records = payload.get("records", [])

            # Detectar si es archivo de historial (records es dict con 'prices')
            if isinstance(records, dict) and "prices" in records:
                flattened_rows.extend(
                    _flatten_market_chart(metadata, records)
                )
            elif isinstance(records, list):
                for record in records:
                    record["extracted_at_utc"] = extracted_at
                    record["data_source"] = source
                    flattened_rows.append(record)
            else:
                logging.warning(
                    f"Formato de 'records' no reconocido en '{file_path}', "
                    f"omitido."
                )

        except (json.JSONDecodeError, OSError) as exc:
            logging.warning(
                f"Omitiendo archivo corrupto o ilegible '{file_path}': {exc}"
            )

    if not flattened_rows:
        raise ValueError(
            "Los archivos Bronze existen pero no contienen registros "
            "válidos en 'records'."
        )

    logging.info(
        f"Cargados {len(flattened_rows)} registros crudos desde "
        f"{len(json_files)} archivo(s)."
    )
    return pd.DataFrame(flattened_rows)


def curate_silver_dataframe(df_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Aplica selección de esquema, casteo estricto de tipos, normalización de
    textos y fechas, filtrado de registros inválidos y deduplicación.

    Soporta columnas opcionales (high_24h_usd, low_24h_usd, etc.) que pueden
    no estar presentes en datos de historial de market_chart.

    Parameters
    ----------
    df_raw : pd.DataFrame
        DataFrame crudo cargado desde la capa Bronze.

    Returns
    -------
    pd.DataFrame
        DataFrame curado con esquema Silver, tipos correctos y sin
        duplicados por (coin_id, api_last_updated).
    """
    # Seleccionar solo columnas que existan del mapeo
    present_cols = [col for col in COLUMN_MAPPING.keys() if col in df_raw.columns]
    df = df_raw[present_cols + ["extracted_at_utc", "data_source"]].copy()
    df = df.rename(columns=COLUMN_MAPPING)

    # --- Paso 3: Normalización de texto y claves ---
    df["coin_id"] = df["coin_id"].astype(str).str.strip().str.lower()
    if "symbol" in df.columns:
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    if "name" in df.columns:
        df["name"] = df["name"].astype(str).str.strip()
    df["data_source"] = df["data_source"].astype(str).str.strip()

    # --- Paso 4: Casteo numérico seguro ---
    for col in NUMERIC_FLOAT_COLS:
        if col in df.columns:
            df[col] = (
                pd.to_numeric(df[col], errors="coerce")
                .fillna(0.0)
                .astype("float64")
            )

    if "market_cap_rank" in df.columns:
        df["market_cap_rank"] = (
            pd.to_numeric(df["market_cap_rank"], errors="coerce")
            .fillna(0)
            .astype("int32")
        )

    # --- Paso 5: Normalización temporal en UTC ---
    df["api_last_updated"] = pd.to_datetime(
        df["api_last_updated"], utc=True, errors="coerce"
    )
    df["extracted_at_utc"] = pd.to_datetime(
        df["extracted_at_utc"], utc=True, errors="coerce"
    )

    # --- Paso 6: Filtrado de registros inválidos ---
    df = df.dropna(subset=["coin_id", "api_last_updated"])

    # --- Paso 7: Deduplicación idempotente ---
    initial_count = len(df)
    df = (
        df.sort_values(by="extracted_at_utc", ascending=True)
        .drop_duplicates(subset=["coin_id", "api_last_updated"], keep="last")
        .reset_index(drop=True)
    )
    dropped = initial_count - len(df)
    if dropped > 0:
        logging.info(
            f"Deduplicación aplicada: {dropped} registro(s) redundante(s) "
            f"eliminado(s)."
        )

    return df


def write_silver_parquet(df_silver: pd.DataFrame) -> None:
    """
    Persiste el DataFrame curado en formato Apache Parquet particionado por
    coin_id en la carpeta SILVER_DIR.
    """
    os.makedirs(SILVER_DIR, exist_ok=True)
    table = pa.Table.from_pandas(df_silver, preserve_index=False)

    pq.write_to_dataset(
        table,
        root_path=SILVER_DIR,
        partition_cols=["coin_id"],
        compression="snappy",
        existing_data_behavior="delete_matching",
    )
    logging.info(
        f"Capa Silver materializada en '{SILVER_DIR}' "
        f"({len(df_silver)} filas únicas)."
    )


def run_silver_pipeline() -> None:
    """Orquesta la ejecución completa de la capa Silver."""
    df_raw = load_bronze_payloads()
    df_silver = curate_silver_dataframe(df_raw)
    write_silver_parquet(df_silver)


if __name__ == "__main__":
    try:
        run_silver_pipeline()
    except Exception as exc:
        logging.critical(
            f"Fallo crítico en la capa Silver: {exc}", exc_info=True
        )
        raise SystemExit(1)
