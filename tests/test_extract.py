"""Tests de la capa Bronze (extracción)."""

import pandas as pd

from src.extract import fetch_crypto_markets, save_raw_payload


def test_fetch_crypto_markets_returns_list():
    data = fetch_crypto_markets(coin_ids=["bitcoin"])
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == "bitcoin"


def test_save_raw_payload_creates_file(tmp_path):
    from pathlib import Path

    import src.extract as extract_mod

    original_bronze = extract_mod.BRONZE_DIR
    extract_mod.BRONZE_DIR = tmp_path / "bronze"

    try:
        data = [{"id": "bitcoin", "symbol": "btc", "current_price": 50000}]
        path = save_raw_payload(data)
        assert path.exists()
        assert path.suffix == ".json"
    finally:
        extract_mod.BRONZE_DIR = original_bronze


def test_fetch_crypto_markets_has_expected_fields():
    data = fetch_crypto_markets(coin_ids=["bitcoin", "ethereum"])
    assert len(data) == 2
    for record in data:
        assert "id" in record
        assert "current_price" in record
        assert "last_updated" in record
