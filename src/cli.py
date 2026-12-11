"""
CLI unificada del Crypto Lakehouse.

Permite ejecutar cada capa de forma independiente o el pipeline completo,
además de levantar la API REST y validar calidad de datos.

Uso:
    python -m src.cli extract
    python -m src.cli historical
    python -m src.cli transform
    python -m src.cli gold
    python -m src.cli pipeline
    python -m src.cli quality
    python -m src.cli serve-api
"""

import argparse
import logging
import sys
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (CLI) %(message)s",
)

logger = logging.getLogger("crypto-lakehouse")


def cmd_extract(args: argparse.Namespace) -> None:
    from src.extract import run_extraction

    run_extraction()


def cmd_historical(args: argparse.Namespace) -> None:
    from src.extract_historical import run_historical_extraction

    coins = args.coins.split(",") if args.coins else None
    run_historical_extraction(coin_ids=coins, days=args.days)


def cmd_transform(args: argparse.Namespace) -> None:
    from src.transform_silver import run_silver_pipeline

    run_silver_pipeline()


def cmd_gold(args: argparse.Namespace) -> None:
    from src.model_gold import build_gold_layer

    build_gold_layer()


def cmd_pipeline(args: argparse.Namespace) -> None:
    from src.pipeline import run_full_lakehouse_pipeline

    run_full_lakehouse_pipeline()


def cmd_quality(args: argparse.Namespace) -> None:
    import json
    from pathlib import Path

    import pandas as pd

    from .extract import fetch_crypto_markets

    from .quality import run_quality_checks

    data = fetch_crypto_markets()
    df = pd.DataFrame(data)
    report = run_quality_checks(df)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["passed"]:
        sys.exit(1)


def cmd_serve_api(args: argparse.Namespace) -> None:
    import uvicorn

    from .api import app

    uvicorn.run(app, host=args.host, port=args.port)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crypto-lakehouse",
        description="Orquestador del Crypto Lakehouse (Bronze → Silver → Gold)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser("extract", help="Extrae datos actuales de CoinGecko (Bronze)")
    p_extract.set_defaults(func=cmd_extract)

    p_hist = sub.add_parser("historical", help="Extrae precios históricos de los últimos N días (Bronze)")
    p_hist.add_argument("--coins", type=str, default=None, help="Lista separada por comas (ej. bitcoin,ethereum)")
    p_hist.add_argument("--days", type=int, default=30, help="Días de historial")
    p_hist.set_defaults(func=cmd_historical)

    p_transform = sub.add_parser("transform", help="Curación y particionado Parquet (Silver)")
    p_transform.set_defaults(func=cmd_transform)

    p_gold = sub.add_parser("gold", help="Modelado OLAP con DuckDB y KPIs (Gold)")
    p_gold.set_defaults(func=cmd_gold)

    p_pipeline = sub.add_parser("pipeline", help="Ejecuta Bronze → Silver → Gold en secuencia")
    p_pipeline.set_defaults(func=cmd_pipeline)

    p_quality = sub.add_parser("quality", help="Ejecuta chequeos de calidad de datos")
    p_quality.set_defaults(func=cmd_quality)

    p_api = sub.add_parser("serve-api", help="Levanta la API REST de Gold con FastAPI/uvicorn")
    p_api.add_argument("--host", type=str, default="0.0.0.0")
    p_api.add_argument("--port", type=int, default=8000)
    p_api.set_defaults(func=cmd_serve_api)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
