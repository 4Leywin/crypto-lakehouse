import os
import glob
import json
import logging
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Silver) %(message)s"
)

BRONZE_DIR = os.path.join("data", "bronze")
SILVER_DIR = os.path.join("data", "silver")

# Mapeo explícito de campos de CoinGecko hacia esquema analítico estandarizado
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
    "last_updated": "api_last_updated"
}

NUMERIC_FLOAT_COLS = [
    "price_usd",
    "market_cap_usd",
    "total_volume_usd",
    "high_24h_usd",
    "low_24h_usd",
    "price_change_24h_usd",
    "price_change_pct_24h"
]


def load_bronze_payloads() -> pd.DataFrame:
    """Lee recursivamente todos los JSON crudos de data/bronze/ y aplana records + metadata."""
    pattern = os.path.join(BRONZE_DIR, "**", "*.json")
    json_files = sorted(glob.glob(pattern, recursive=True))

    if not json_files:
        raise FileNotFoundError(
            f"No se encontraron archivos JSON en '{BRONZE_DIR}'. Ejecuta 'python -m src.extract' primero."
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

            for record in records:
                record["extracted_at_utc"] = extracted_at
                record["data_source"] = source
                flattened_rows.append(record)

        except (json.JSONDecodeError, OSError) as exc:
            logging.warning(f"Omitiendo archivo corrupto o ilegible '{file_path}': {exc}")

    if not flattened_rows:
        raise ValueError("Los archivos Bronze existen pero no contienen registros válidos en 'records'.")

    logging.info(f"Cargados {len(flattened_rows)} registros crudos desde {len(json_files)} archivo(s).")
    return pd.DataFrame(flattened_rows)


def curate_silver_dataframe(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Aplica selección de esquema, casteo estricto de tipos y deduplicación."""
    present_cols = [col for col in COLUMN_MAPPING.keys() if col in df_raw.columns]
    df = df_raw[present_cols + ["extracted_at_utc", "data_source"]].copy()
    df = df.rename(columns=COLUMN_MAPPING)

    # 1. Normalización de texto y claves
    df["coin_id"] = df["coin_id"].astype(str).str.strip().str.lower()
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df["name"] = df["name"].astype(str).str.strip()
    df["data_source"] = df["data_source"].astype(str).str.strip()

    # 2. Casteo numérico seguro
    for col in NUMERIC_FLOAT_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype("float64")

    df["market_cap_rank"] = (
        pd.to_numeric(df["market_cap_rank"], errors="coerce")
        .fillna(0)
        .astype("int32")
    )

    # 3. Normalización temporal en UTC
    df["api_last_updated"] = pd.to_datetime(df["api_last_updated"], utc=True, errors="coerce")
    df["extracted_at_utc"] = pd.to_datetime(df["extracted_at_utc"], utc=True, errors="coerce")

    # Descartar registros sin clave primaria o timestamp válido
    df = df.dropna(subset=["coin_id", "api_last_updated"])

    # 4. Deduplicación idempotente: conservar la extracción más reciente por (coin_id, api_last_updated)
    initial_count = len(df)
    df = (
        df.sort_values(by="extracted_at_utc", ascending=True)
        .drop_duplicates(subset=["coin_id", "api_last_updated"], keep="last")
        .reset_index(drop=True)
    )
    dropped = initial_count - len(df)
    if dropped > 0:
        logging.info(f"Deduplicación aplicada: {dropped} registro(s) redundante(s) eliminado(s).")

    return df


def write_silver_parquet(df_silver: pd.DataFrame) -> None:
    """Persiste el DataFrame curado en formato Parquet particionado por coin_id."""
    os.makedirs(SILVER_DIR, exist_ok=True)
    table = pa.Table.from_pandas(df_silver, preserve_index=False)

    pq.write_to_dataset(
        table,
        root_path=SILVER_DIR,
        partition_cols=["coin_id"],
        compression="snappy",
        existing_data_behavior="delete_matching"
    )
    logging.info(f"Capa Silver materializada en '{SILVER_DIR}' ({len(df_silver)} filas únicas).")


def run_silver_pipeline() -> None:
    df_raw = load_bronze_payloads()
    df_silver = curate_silver_dataframe(df_raw)
    write_silver_parquet(df_silver)


if __name__ == "__main__":
    try:
        run_silver_pipeline()
    except Exception as exc:
        logging.critical(f"Fallo crítico en la capa Silver: {exc}", exc_info=True)
        raise SystemExit(1)
