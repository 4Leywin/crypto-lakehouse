import time
import logging
from .extract import run_extraction
from .extract_historical import run_historical_extraction
from .transform_silver import run_silver_pipeline
from .model_gold import build_gold_layer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Orchestrator) %(message)s"
)


def run_full_lakehouse_pipeline() -> None:
    """Orquesta la ejecución secuencial Medallion: Bronze -> Silver -> Gold."""
    t_start = time.perf_counter()
    logging.info("=== INICIANDO PIPELINE CRYPTO LAKEHOUSE ===")

    try:
        logging.info("[0/4] Ejecutando ingesta histórica de series de tiempo...")
        run_historical_extraction()

        logging.info("[1/4] Ejecutando capa Bronze (Extracción API CoinGecko)...")
        run_extraction()

        logging.info("[2/4] Ejecutando capa Silver (Curación y Particionado Parquet)...")
        run_silver_pipeline()

        logging.info("[3/4] Ejecutando capa Gold (Modelado OLAP con DuckDB)...")
        build_gold_layer()

        elapsed = round(time.perf_counter() - t_start, 2)
        logging.info(f"=== PIPELINE COMPLETADO EXITOSAMENTE EN {elapsed}s ===")

    except Exception as exc:
        logging.critical(f"=== PIPELINE ABORTADO POR ERROR: {exc} ===", exc_info=True)
        raise SystemExit(1)


if __name__ == "__main__":
    run_full_lakehouse_pipeline()
