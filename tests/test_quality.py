"""Tests de calidad de datos (Data Quality)."""

import pandas as pd

from src.quality import (
    validate_duplicates,
    validate_nulls,
    validate_price_range,
    validate_schema,
    run_quality_checks,
)


def test_validate_schema_passes():
    df = pd.DataFrame({"id": ["btc"], "current_price": [50000], "market_cap": [1e12], "last_updated": ["2026-01-01"]})
    assert validate_schema(df)["passed"] is True


def test_validate_schema_fails():
    df = pd.DataFrame({"symbol": ["btc"]})
    assert validate_schema(df)["passed"] is False


def test_validate_nulls_passes():
    df = pd.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})
    assert validate_nulls(df, max_null_pct=0.5)["passed"] is True


def test_validate_nulls_fails():
    df = pd.DataFrame({"a": [1, None, None], "b": [4, 5, 6]})
    assert validate_nulls(df, max_null_pct=0.5)["passed"] is False


def test_validate_price_range_passes():
    df = pd.DataFrame({"current_price": [50000, 3000]})
    assert validate_price_range(df, min_price=0)["passed"] is True


def test_validate_duplicates_passes():
    df = pd.DataFrame({"id": ["btc", "eth"], "last_updated": ["t1", "t2"]})
    assert validate_duplicates(df)["passed"] is True


def test_validate_duplicates_fails():
    df = pd.DataFrame({"id": ["btc", "btc"], "last_updated": ["t1", "t1"]})
    assert validate_duplicates(df)["passed"] is False


def test_run_quality_checks_returns_report():
    df = pd.DataFrame(
        {
            "id": ["btc", "eth"],
            "current_price": [50000, 3000],
            "market_cap": [1e12, 4e11],
            "last_updated": ["2026-01-01", "2026-01-01"],
        }
    )
    report = run_quality_checks(df)
    assert report["passed"] is True
    assert report["total_checks"] == 4
