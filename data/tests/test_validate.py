"""Unit tests for data validation and anomaly flagging."""

from pathlib import Path
import pandas as pd

from data.validate import find_missing_trading_days, flag_anomalies, validate_prices


def test_flag_anomalies_and_validate_report(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {"date": "2026-01-01", "ticker": "TCS", "open": 100, "high": 100, "low": 100, "close": 100.0, "adj_close": 100.0, "volume": 1000},
            {"date": "2026-01-02", "ticker": "TCS", "open": 100, "high": 130, "low": 100, "close": 125.0, "adj_close": 125.0, "volume": 2000},
            {"date": "2026-01-15", "ticker": "TCS", "open": 125, "high": 126, "low": 124, "close": 125.0, "adj_close": 125.0, "volume": 1000},
        ]
    )

    flags = flag_anomalies(df, return_threshold=0.20)
    assert len(flags) == 1
    assert flags.loc[0, "date"] == "2026-01-02"

    gaps = find_missing_trading_days(df, max_gap_days=7)
    assert len(gaps) == 1
    assert gaps.loc[0, "gap_days"] == 13

    flags_csv = tmp_path / "flags.csv"
    report = validate_prices(df, flags_path=flags_csv)
    assert flags_csv.exists()
    written_flags = pd.read_csv(flags_csv)
    assert list(written_flags.columns) == ["date", "ticker", "check", "detail"]
    assert set(written_flags["check"]) == {"missing_trading_days", "move_beyond_20pct"}
    assert report["stocks"] == 1
    assert report["rows"] == 3
    assert report["flagged_moves"] == 1
    assert report["large_gaps"] == 1
    assert report["total_flags"] == 2
