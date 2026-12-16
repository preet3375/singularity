"""Unit tests for raw data parsing."""

from pathlib import Path
import pandas as pd
import pytest

from data.config import STANDARD_COLUMNS
from data.parse import parse_all_raw_stocks, parse_raw_stock_csv


def test_parse_raw_stock_csv_yfinance_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "TCS.csv"
    csv_path.write_text(
        "Date,Open,High,Low,Close,Adj Close,Volume\n"
        "2026-12-10,3500,3550,3480,3520,3520,150000\n",
        encoding="utf-8",
    )

    df = parse_raw_stock_csv(csv_path)
    assert list(df.columns) == STANDARD_COLUMNS
    assert df.loc[0, "ticker"] == "TCS"
    assert df.loc[0, "close"] == 3520


def test_parse_raw_stock_csv_missing_required_raises(tmp_path: Path) -> None:
    csv_path = tmp_path / "BAD.csv"
    csv_path.write_text("Date,Open,Close\n2026-12-10,100,105\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required columns"):
        parse_raw_stock_csv(csv_path)


def test_parse_all_raw_stocks_filters_tickers(tmp_path: Path) -> None:
    for name in ("TCS", "INFY"):
        (tmp_path / f"{name}.csv").write_text(
            "Date,Open,High,Low,Close,Volume\n"
            "2026-12-10,100,110,95,105,1000\n",
            encoding="utf-8",
        )

    df = parse_all_raw_stocks(raw_dir=tmp_path, tickers=["TCS"])
    assert len(df) == 1
    assert df.loc[0, "ticker"] == "TCS"
