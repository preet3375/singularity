"""Unit tests for NSE bhavcopy reconciliation (holidays, zero-volume, special sessions)."""

from datetime import date
import pandas as pd

from data.reconcile import reconcile_with_bhavcopy


def test_reconcile_fixes_zero_volume_removes_holiday_and_fills_special_session() -> None:
    df = pd.DataFrame(
        [
            {"date": "2026-01-14", "ticker": "INFY", "open": 100, "high": 105, "low": 99, "close": 102, "adj_close": 102, "volume": 1000.0},
            {"date": "2026-01-15", "ticker": "INFY", "open": 102, "high": 102, "low": 102, "close": 102, "adj_close": 102, "volume": 0.0},
            {"date": "2026-01-16", "ticker": "INFY", "open": 102, "high": 104, "low": 101, "close": 103, "adj_close": 103, "volume": 0.0},
            {"date": "2026-02-02", "ticker": "INFY", "open": 105, "high": 106, "low": 104, "close": 105, "adj_close": 105, "volume": 1200.0},
        ]
    )

    def mock_bhavcopy(d: date, _tickers: list[str] | None) -> pd.DataFrame:
        if d == date(2026, 1, 15):
            # Market holiday -> no bhavcopy
            return pd.DataFrame()
        if d == date(2026, 1, 16):
            # Positive traded quantity in NSE bhavcopy
            return pd.DataFrame(
                [{"date": "2026-01-16", "ticker": "INFY", "open": 102, "high": 105, "low": 101, "close": 104, "adj_close": 104, "volume": 2500.0}]
            )
        if d == date(2026, 2, 1):
            # Special Sunday trading session
            return pd.DataFrame(
                [{"date": "2026-02-01", "ticker": "INFY", "open": 104, "high": 106, "low": 103, "close": 105, "adj_close": 105, "volume": 1800.0}]
            )
        return pd.DataFrame()

    reconciled, stats = reconcile_with_bhavcopy(
        df,
        tickers=["INFY"],
        special_sessions=("2026-02-01",),
        confirmed_holidays=("2026-01-15",),
        bhavcopy_fetcher=mock_bhavcopy,
    )

    assert stats["removed_holiday_rows"] == 1
    assert stats["fixed_zero_volume"] == 1
    assert stats["added_missing_rows"] == 1
    assert "2026-01-15" not in set(reconciled["date"])
    assert "2026-02-01" in set(reconciled["date"])
    assert reconciled.loc[reconciled["date"] == "2026-01-16", "volume"].iloc[0] == 2500.0
