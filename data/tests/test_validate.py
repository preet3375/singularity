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


def test_non_eq_series_rows_are_flagged(tmp_path: Path) -> None:
    from data.validate import find_non_eq_series_rows

    bhav_dir = tmp_path / "bhavcopy"
    bhav_dir.mkdir()
    (bhav_dir / "2024-03-02.csv").write_text(
        "TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n"
        "2024-03-02,JPPOWER,BE,10,11,9,10.5,1000\n"
        "2024-03-02,INFY,EQ,1500,1520,1490,1510,5000\n",
        encoding="utf-8",
    )
    df = pd.DataFrame(
        [
            {"date": "2024-03-02", "ticker": "JPPOWER", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000.0},
            {"date": "2024-03-02", "ticker": "INFY", "open": 1500, "high": 1520, "low": 1490, "close": 1510, "volume": 5000.0},
        ]
    )
    flagged = find_non_eq_series_rows(df, bhavcopy_dir=bhav_dir)
    assert len(flagged) == 1
    assert flagged.loc[0, "ticker"] == "JPPOWER"
    assert flagged.loc[0, "check"] == "non_eq_series"
