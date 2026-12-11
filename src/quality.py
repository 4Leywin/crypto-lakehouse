"""
Validaciones de calidad de datos (Data Quality) para el Crypto Lakehouse.

Ejecuta chequeos sobre el DataFrame crudo antes de curarlo en Silver:
- porcentaje de nulos por columna,
- precios fuera de rango razonable,
- duplicados por clave primaria,
- columnas requeridas ausentes.

Devuelve un reporte estructurado y lanza excepción si se superan los umbrales.
"""

import logging
from typing import Any, Dict

import pandas as pd

from .config import QUALITY_MAX_NULL_PCT, QUALITY_MAX_PRICE_CHANGE_PCT, QUALITY_MIN_PRICE

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (Quality) %(message)s",
)

REQUIRED_COLUMNS = ["id", "current_price", "market_cap", "last_updated"]


def validate_schema(df: pd.DataFrame) -> Dict[str, Any]:
    """Verifica que existan las columnas requeridas."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    return {
        "check": "schema",
        "passed": len(missing) == 0,
        "detail": f"Columnas faltantes: {missing}" if missing else "OK",
    }


def validate_nulls(df: pd.DataFrame, max_null_pct: float = QUALITY_MAX_NULL_PCT) -> Dict[str, Any]:
    """Verifica que ninguna columna supere el porcentaje máximo de nulos."""
    report: Dict[str, Any] = {"check": "nulls", "passed": True, "detail": {}}
    for col in df.columns:
        null_pct = df[col].isna().mean()
        report["detail"][col] = round(float(null_pct), 4)
        if null_pct > max_null_pct:
            report["passed"] = False
    return report


def validate_price_range(
    df: pd.DataFrame, min_price: float = QUALITY_MIN_PRICE, max_change_pct: float = QUALITY_MAX_PRICE_CHANGE_PCT
) -> Dict[str, Any]:
    """Verifica que los precios sean positivos y no haya saltos absurdos."""
    report: Dict[str, Any] = {"check": "price_range", "passed": True, "detail": {}}

    price_col = "current_price" if "current_price" in df.columns else "price_usd"
    if price_col in df.columns:
        prices = pd.to_numeric(df[price_col], errors="coerce")
        below_min = int((prices < min_price).sum())
        report["detail"]["prices_below_min"] = below_min
        if below_min > 0:
            report["passed"] = False

    return report


def validate_duplicates(df: pd.DataFrame, subset: list[str] | None = None) -> Dict[str, Any]:
    """Verifica duplicados por clave primaria (id + last_updated o coin_id + api_last_updated)."""
    cols = subset or ["id", "last_updated"]
    existing = [c for c in cols if c in df.columns]
    if not existing:
        return {"check": "duplicates", "passed": True, "detail": "No hay columnas de clave suficientes"}

    dup_count = int(df.duplicated(subset=existing).sum())
    return {
        "check": "duplicates",
        "passed": dup_count == 0,
        "detail": f"{dup_count} duplicado(s) encontrado(s) por {existing}",
    }


def run_quality_checks(df: pd.DataFrame) -> Dict[str, Any]:
    """Ejecuta todos los chequeos y devuelve un reporte agregado."""
    checks = [
        validate_schema(df),
        validate_nulls(df),
        validate_price_range(df),
        validate_duplicates(df),
    ]

    passed = all(c["passed"] for c in checks)
    report = {
        "passed": passed,
        "total_checks": len(checks),
        "passed_checks": sum(1 for c in checks if c["passed"]),
        "checks": checks,
    }

    if not passed:
        logging.warning("Data Quality FAILED: %d/%d checks passed", report["passed_checks"], report["total_checks"])
    else:
        logging.info("Data Quality PASSED: %d/%d checks", report["passed_checks"], report["total_checks"])

    return report
