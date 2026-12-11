"""Tests de la capa Silver (curación y transformación)."""

import pandas as pd

from src.transform_silver import COLUMN_MAPPING, curate_silver_dataframe


def test_curator_renames_columns():
    raw = pd.DataFrame(
        [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": 50000,
                "market_cap": 1000000000000,
                "market_cap_rank": 1,
                "total_volume": 20000000000,
                "high_24h": 51000,
                "low_24h": 49000,
                "price_change_24h": 500,
                "price_change_percentage_24h": 1.0,
                "last_updated": "2026-01-01T00:00:00Z",
                "extracted_at_utc": "2026-01-01T01:00:00Z",
                "data_source": "test",
            }
        ]
    )

    df = curate_silver_dataframe(raw)

    for silver_col in COLUMN_MAPPING.values():
        assert silver_col in df.columns, f"Falta columna {silver_col}"

    assert df["coin_id"].iloc[0] == "bitcoin"
    assert df["symbol"].iloc[0] == "BTC"
    assert df["name"].iloc[0] == "Bitcoin"
    assert df["price_usd"].iloc[0] == 50000.0
    assert df["market_cap_rank"].iloc[0] == 1


def test_curator_handles_missing_values():
    raw = pd.DataFrame(
        [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": None,
                "market_cap": None,
                "market_cap_rank": None,
                "total_volume": None,
                "high_24h": None,
                "low_24h": None,
                "price_change_24h": None,
                "price_change_percentage_24h": None,
                "last_updated": "2026-01-01T00:00:00Z",
                "extracted_at_utc": "2026-01-01T01:00:00Z",
                "data_source": "test",
            }
        ]
    )

    df = curate_silver_dataframe(raw)
    assert df["price_usd"].iloc[0] == 0.0
    assert df["market_cap_rank"].iloc[0] == 0


def test_curator_deduplicates_keeps_latest():
    raw = pd.DataFrame(
        [
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": 50000,
                "market_cap": 1000000000000,
                "market_cap_rank": 1,
                "total_volume": 20000000000,
                "high_24h": 51000,
                "low_24h": 49000,
                "price_change_24h": 500,
                "price_change_percentage_24h": 1.0,
                "last_updated": "2026-01-01T00:00:00Z",
                "extracted_at_utc": "2026-01-01T01:00:00Z",
                "data_source": "test",
            },
            {
                "id": "bitcoin",
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": 51000,
                "market_cap": 1020000000000,
                "market_cap_rank": 1,
                "total_volume": 21000000000,
                "high_24h": 52000,
                "low_24h": 50000,
                "price_change_24h": 600,
                "price_change_percentage_24h": 1.2,
                "last_updated": "2026-01-01T00:00:00Z",
                "extracted_at_utc": "2026-01-01T02:00:00Z",
                "data_source": "test",
            },
        ]
    )

    df = curate_silver_dataframe(raw)
    assert len(df) == 1
    assert df["price_usd"].iloc[0] == 51000.0
