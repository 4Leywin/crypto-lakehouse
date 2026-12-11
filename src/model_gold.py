import os
import logging
import duckdb

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Gold) %(message)s"
)

SILVER_GLOB = os.path.join("data", "silver", "**", "*.parquet").replace("\\", "/")
GOLD_DIR = os.path.join("data", "gold")
DB_PATH = os.path.join(GOLD_DIR, "analytics.duckdb")
SNAPSHOT_PARQUET = os.path.join(GOLD_DIR, "gold_market_snapshot.parquet").replace("\\", "/")
HISTORY_PARQUET = os.path.join(GOLD_DIR, "gold_price_history.parquet").replace("\\", "/")


def build_gold_layer() -> None:
    """Lee la capa Silver en Parquet, calcula KPIs financieros con SQL y materializa Gold."""
    os.makedirs(GOLD_DIR, exist_ok=True)

    # Conectamos a DuckDB (crea el archivo analytics.duckdb si no existe)
    con = duckdb.connect(database=DB_PATH)
    logging.info(f"Conectado a DuckDB en '{DB_PATH}'.")

    # 1. Vista virtual apuntando directo a las carpetas particionadas de Silver
    con.execute(f"""
        CREATE OR REPLACE VIEW v_silver_markets AS
        SELECT * 
        FROM read_parquet('{SILVER_GLOB}', hive_partitioning = true);
    """)

    total_silver = con.execute("SELECT COUNT(*) FROM v_silver_markets;").fetchone()[0]
    logging.info(f"Registros escaneados desde Silver: {total_silver}")

    # 2. Tabla Gold: Último snapshot por activo + métricas financieras derivadas
    con.execute("""
        CREATE OR REPLACE TABLE gold_market_snapshot AS
        WITH ranked_snapshots AS (
            SELECT
                coin_id,
                symbol,
                name,
                market_cap_rank,
                price_usd,
                market_cap_usd,
                total_volume_usd,
                high_24h_usd,
                low_24h_usd,
                price_change_pct_24h,
                api_last_updated,
                ROW_NUMBER() OVER (
                    PARTITION BY coin_id
                    ORDER BY api_last_updated DESC, extracted_at_utc DESC
                ) AS rn
            FROM v_silver_markets
        )
        SELECT
            coin_id,
            symbol,
            name,
            market_cap_rank,
            price_usd,
            market_cap_usd,
            total_volume_usd,
            high_24h_usd,
            low_24h_usd,
            price_change_pct_24h,
            -- Diferencia absoluta entre máximo y mínimo de las últimas 24h
            ROUND(high_24h_usd - low_24h_usd, 4) AS spread_24h_usd,
            -- Volatilidad intradía porcentual: ((High - Low) / Low) * 100
            ROUND(
                CASE
                    WHEN low_24h_usd > 0 THEN ((high_24h_usd - low_24h_usd) / low_24h_usd) * 100
                    ELSE 0.0
                END, 2
            ) AS intraday_volatility_pct,
            -- Ratio de liquidez / rotación: Volumen 24h dividido entre Capitalización
            ROUND(
                CASE
                    WHEN market_cap_usd > 0 THEN (total_volume_usd / market_cap_usd)
                    ELSE 0.0
                END, 4
            ) AS turnover_ratio,
            api_last_updated AS last_snapshot_time
        FROM ranked_snapshots
        WHERE rn = 1
        ORDER BY market_cap_rank ASC;
    """)
    logging.info("Tabla 'gold_market_snapshot' materializada en DuckDB.")

    # 3. Tabla Gold: Series de tiempo históricas de precios
    con.execute("""
        CREATE OR REPLACE TABLE gold_price_history AS
        SELECT
            coin_id,
            symbol,
            name,
            CAST(api_last_updated AS TIMESTAMP) AS snapshot_time,
            price_usd,
            market_cap_usd,
            total_volume_usd
        FROM v_silver_markets
        WHERE price_usd IS NOT NULL
        ORDER BY coin_id, snapshot_time;
    """)
    history_count = con.execute("SELECT COUNT(*) FROM gold_price_history;").fetchone()[0]
    logging.info(f"Tabla 'gold_price_history' materializada en DuckDB ({history_count} filas).")

    # 4. Exportar la tabla Gold a un Parquet único y liviano para consumo de BI/Streamlit
    con.execute(f"""
        COPY gold_market_snapshot
        TO '{SNAPSHOT_PARQUET}' (FORMAT PARQUET, COMPRESSION 'SNAPPY');
    """)
    logging.info(f"Snapshot Gold exportado en '{SNAPSHOT_PARQUET}'.")

    # 5. Exportar el historial de precios a Parquet
    con.execute(f"""
        COPY gold_price_history
        TO '{HISTORY_PARQUET}' (FORMAT PARQUET, COMPRESSION 'SNAPPY');
    """)
    logging.info(f"Historial de precios exportado en '{HISTORY_PARQUET}'.")

    # 6. Mostrar resultado en consola
    preview_df = con.execute("""
        SELECT
            symbol,
            price_usd,
            spread_24h_usd,
            intraday_volatility_pct,
            turnover_ratio
        FROM gold_market_snapshot;
    """).df()

    print("\n--- Capa Gold: Métricas Calculadas ---")
    print(preview_df.to_string(index=False))

    con.close()


if __name__ == "__main__":
    try:
        build_gold_layer()
    except Exception as exc:
        logging.critical(f"Fallo crítico en la capa Gold: {exc}", exc_info=True)
        raise SystemExit(1)
