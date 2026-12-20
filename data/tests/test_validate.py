"""Unit tests for data validation and anomaly flagging."""

from pathlib import Path
import pandas as pd

from data.validate import find_missing_trading_days, flag_anomalies, validate_prices


def test_flag_anomalies_and_validate_report(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {"date": "2026-01-01", "ticker": "TCS", "open": 100, "high": 100, "low": 100, "close": 100.0, "adj_close": 100.0, "volume": 1000.0},
            {"date": "2026-01-02", "ticker": "TCS", "open": 100, "high": 130, "low": 100, "close": 125.0, "adj_close": 125.0, "volume": 2000.0},
            {"date": "2026-01-15", "ticker": "TCS", "open": 125, "high": 126, "low": 124, "close": 125.0, "adj_close": 125.0, "volume": 0.0},
        ]
    )

    flags = flag_anomalies(df, return_threshold=0.20)
    assert len(flags) == 1
    assert flags.loc[0, "date"] == "2026-01-02"

    gaps = find_missing_trading_days(df, max_gap_days=4)
    assert len(gaps) == 1
    assert gaps.loc[0, "gap_days"] == 13

    flags_csv = tmp_path / "flags.csv"
    report = validate_prices(df, flags_path=flags_csv)
    assert flags_csv.exists()
    assert report["stocks"] == 1
    assert report["rows"] == 3
    assert report["flagged_moves"] == 1
    assert report["large_gaps"] == 1

    logged = pd.read_csv(flags_csv)
    assert "zero_volume" in set(logged["check"])


def test_pre_clean_structural_issues_are_logged(tmp_path: Path) -> None:
    pre_clean = pd.DataFrame(
        [
            {"date": "2026-01-02", "ticker": "TCS", "open": None, "high": 110, "low": 95, "close": 100.0, "volume": 1000.0},
            {"date": "2026-01-02", "ticker": "TCS", "open": 100, "high": 110, "low": 95, "close": -5.0, "volume": 1000.0},
        ]
    )
    cleaned = pd.DataFrame(columns=["date", "ticker", "open", "high", "low", "close", "adj_close", "volume"])
    flags_csv = tmp_path / "flags.csv"

    validate_prices(cleaned, flags_path=flags_csv, pre_clean_df=pre_clean)
    logged = pd.read_csv(flags_csv)
    checks = set(logged["check"])
    assert "missing_ohlc" in checks
    assert "price_above_zero" in checks
    assert "one_row_per_date_ticker" in checks
