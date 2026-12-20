"""Unit tests for data cleaning."""

import pandas as pd

from data.clean import clean_prices


def test_clean_prices_deduplicates_and_drops_invalid() -> None:
    raw = pd.DataFrame(
        [
            {"date": "2026-12-11", "ticker": " tcs ", "open": "3520", "high": "3580", "low": "3510", "close": "3560", "adj_close": "3560", "volume": "180000"},
            {"date": "2026-12-10", "ticker": "TCS", "open": 3500, "high": 3550, "low": 3480, "close": 3520, "adj_close": 3520, "volume": 150000},
            {"date": "2026-12-10", "ticker": "TCS", "open": 3505, "high": 3550, "low": 3480, "close": 3525, "adj_close": 3525, "volume": 155000},
            {"date": "2026-12-10", "ticker": "INFY", "open": 100, "high": 110, "low": 95, "close": -5, "adj_close": -5, "volume": 1000},
            {"date": "bad-date", "ticker": "INFY", "open": 100, "high": 110, "low": 95, "close": 105, "adj_close": 105, "volume": 1000},
        ]
    )

    cleaned = clean_prices(raw)
    assert len(cleaned) == 2
    assert list(cleaned["date"]) == ["2026-12-10", "2026-12-11"]
    assert cleaned.loc[0, "close"] == 3525.0
    assert cleaned.loc[1, "ticker"] == "TCS"


def test_clean_prices_drops_missing_open_high_low() -> None:
    raw = pd.DataFrame(
        [
            {"date": "2026-12-10", "ticker": "TCS", "open": None, "high": 3550, "low": 3480, "close": 3520, "volume": 1000},
            {"date": "2026-12-11", "ticker": "TCS", "open": 3520, "high": 3580, "low": 3510, "close": 3560, "volume": 1000},
        ]
    )

    cleaned = clean_prices(raw)
    assert len(cleaned) == 1
    assert cleaned.loc[0, "date"] == "2026-12-11"
