"""Unit tests for NSE bhavcopy reconciliation (holidays, zero-volume, special sessions)."""

from datetime import date
import pandas as pd

from data.reconcile import reconcile_with_bhavcopy
from data.config import BHAVCOPY_DIR
from data.parse import parse_bhavcopy_csv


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


def test_reconcile_repairs_thangamayl_rights_window() -> None:
    df = pd.DataFrame(
        [
            {"date": "2025-01-31", "ticker": "THANGAMAYL", "open": 1759.4, "high": 1831.15, "low": 1757.35, "close": 1823.45, "adj_close": 1823.45, "volume": 20158.0},
            {"date": "2025-02-01", "ticker": "THANGAMAYL", "open": 1766.67, "high": 1811.72, "low": 1734.60, "close": 1763.09, "adj_close": 1763.09, "volume": 17918.0},
            {"date": "2025-02-11", "ticker": "THANGAMAYL", "open": 1839.0, "high": 1839.0, "low": 1790.0, "close": 1809.30, "adj_close": 1809.30, "volume": 50329.0},
        ]
    )

    def mock_bhavcopy(d: date, _tickers: list[str] | None) -> pd.DataFrame:
        if d == date(2025, 2, 1):
            return pd.DataFrame(
                [{"date": "2025-02-01", "ticker": "THANGAMAYL", "open": 1823.5, "high": 1870.0, "low": 1790.4, "close": 1819.8, "adj_close": 1819.8, "volume": 17360.0}]
            )
        return pd.DataFrame()

    reconciled, stats = reconcile_with_bhavcopy(
        df,
        tickers=["THANGAMAYL"],
        special_sessions=(),
        confirmed_holidays=(),
        bhavcopy_fetcher=mock_bhavcopy,
    )
    assert stats["repaired_vendor_rows"] == 1
    row = reconciled[reconciled["date"] == "2025-02-01"].iloc[0]
    assert row["close"] == 1819.8
    assert row["volume"] == 17360.0


def test_historical_isin_recovers_eternal_equity_bars() -> None:
    # The Jan 15 report also has a BL row with the same ISIN. Only EQ is valid here.
    dates = {
        "2023-11-12": 10534365, "2024-01-15": 53570266, "2024-01-20": 25861344,
        "2024-03-02": 3028812, "2024-05-18": 2548204, "2025-03-18": 79201906,
    }
    base = dict(ticker="ETERNAL", open=100., high=100., low=100., close=100., adj_close=100.)
    bars_in = pd.DataFrame([
        dict(base, date="2023-11-10", volume=1.),
        dict(base, date="2024-01-15", volume=0.),
        dict(base, date="2025-03-18", volume=0.),
    ])
    prices, stats = reconcile_with_bhavcopy(bars_in, ["ETERNAL"])
    assert stats["added_missing_rows"] == 4 and stats["fixed_zero_volume"] == 2
    prices = prices.set_index(["date", "ticker"])
    fields = ["open", "high", "low", "close", "volume"]
    for day, volume in dates.items():
        bars = parse_bhavcopy_csv(BHAVCOPY_DIR / f"{day}.csv", tickers=["ETERNAL"])
        assert len(bars) == 1 and bars.iloc[0]["volume"] == volume
        assert prices.loc[(day, "ETERNAL"), fields].tolist() == bars.iloc[0][fields].tolist()


def test_unavailable_or_wrong_date_report_is_not_a_holiday() -> None:
    bar = dict(date="2025-03-18", ticker="INFY", open=2, high=2, low=2, close=2, volume=0)
    for report in (pd.DataFrame(), pd.DataFrame([dict(bar, date="2025-03-17", volume=50)])):
        fixed, stats = reconcile_with_bhavcopy(
            pd.DataFrame([bar]), ["INFY"], bhavcopy_fetcher=lambda *_: report
        )
        assert stats["removed_holiday_rows"] == 0
        assert fixed["volume"].tolist() == [0]
