"""Unit tests for incremental updates (idempotency, holidays, and split adjustments)."""

from datetime import date
from pathlib import Path
import pandas as pd

from data.store import load_prices
from data.update import update


def test_update_is_idempotent_and_handles_holidays(tmp_path: Path) -> None:
    db_path = tmp_path / "singularity.db"
    csv_path = tmp_path / "prices.csv"
    flags_path = tmp_path / "flags.csv"

    sample = pd.DataFrame(
        [
            {"date": "2026-12-14", "ticker": "TCS", "open": 3500, "high": 3550, "low": 3480, "close": 3520, "adj_close": 3520, "volume": 150000},
            {"date": "2026-12-15", "ticker": "TCS", "open": 3520, "high": 3580, "low": 3510, "close": 3560, "adj_close": 3560, "volume": 180000},
        ]
    )

    # First run: inserts 2 rows
    r1 = update(
        today=date(2026, 12, 15),
        tickers=["TCS"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: sample.copy(),
    )
    assert r1["rows"] == 2

    # Second run with same overlapping data: must not create duplicates
    r2 = update(
        today=date(2026, 12, 16),
        tickers=["TCS"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: sample.copy(),
    )
    assert r2["rows"] == 2
    assert len(load_prices(db_path)) == 2
    exported = pd.read_csv(csv_path)
    assert len(exported) == 2
    assert list(exported.columns) == ["date", "ticker", "open", "high", "low", "close", "volume"]

    # Third run on a market holiday (empty DataFrame): must not crash
    r3 = update(
        today=date(2026, 12, 17),
        tickers=["TCS"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: pd.DataFrame(),
    )
    assert r3["rows"] == 2


def test_update_adjusts_historical_db_rows_once_on_split(tmp_path: Path) -> None:
    db_path = tmp_path / "singularity.db"
    csv_path = tmp_path / "prices.csv"
    flags_path = tmp_path / "flags.csv"

    day1 = pd.DataFrame(
        [{"date": "2026-12-01", "ticker": "TATA", "open": 500, "high": 500, "low": 500, "close": 500, "adj_close": 500, "volume": 1000}]
    )
    update(
        today=date(2026, 12, 1),
        tickers=["TATA"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: day1.copy(),
    )

    # Incremental update brings post-split price + 1:5 split event
    day2 = pd.DataFrame(
        [{"date": "2026-12-10", "ticker": "TATA", "open": 100, "high": 102, "low": 98, "close": 100, "adj_close": 100, "volume": 5000}]
    )
    splits = pd.DataFrame([{"date": "2026-12-10", "ticker": "TATA", "ratio": 5.0}])

    r2 = update(
        today=date(2026, 12, 10),
        tickers=["TATA"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: day2.copy(),
        splits_df=splits,
    )
    assert r2["flagged_moves"] == 0
    stored = load_prices(db_path)
    assert stored.loc[stored["date"] == "2026-12-01", "close"].iloc[0] == 100.0
    assert stored.loc[stored["date"] == "2026-12-01", "volume"].iloc[0] == 5000.0

    # Re-running with same split must NOT double-adjust
    update(
        today=date(2026, 12, 11),
        tickers=["TATA"],
        db_path=db_path,
        prices_csv_path=csv_path,
        flags_path=flags_path,
        fetcher=lambda _t, _s, _e: pd.DataFrame(),
        splits_df=splits,
    )
    stored_after = load_prices(db_path)
    assert stored_after.loc[stored_after["date"] == "2026-12-01", "close"].iloc[0] == 100.0
