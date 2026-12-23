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

    # A fresh CI runner has only the exported dataset and the action ledger.
    update(
        today=date(2026, 12, 11), tickers=["TATA"], db_path=tmp_path / "fresh.db",
        prices_csv_path=csv_path, flags_path=flags_path,
        fetcher=lambda *_: day1.copy(), splits_df=splits,
    )
    assert pd.read_csv(csv_path)["close"].tolist() == [100, 100]
    assert pd.read_csv(csv_path)["volume"].tolist() == [5000, 5000]


def test_yahoo_split_overlap_and_fresh_runner(tmp_path, monkeypatch):
    def download(symbols, **kwargs):
        assert kwargs["actions"] is True
        frame = pd.DataFrame({
            "Open": [100., 100.], "High": [101., 101.], "Low": [99., 99.],
            "Close": [100., 100.], "Volume": [5000., 5000.], "Stock Splits": [0., 5.],
        }, index=pd.DatetimeIndex(["2026-12-09", "2026-12-10"], name="Date"))
        return pd.concat({symbols[0]: frame}, axis=1)

    monkeypatch.setattr("data.download.yf.download", download)
    path = tmp_path / "prices.csv"
    path.write_text(
        "date,ticker,open,high,low,close,volume\n"
        "2026-12-01,TATA,500,505,495,500,1000\n"
        "2026-12-09,TATA,500,505,495,500,1000\n"
    )
    for db in ("old.db", "fresh.db"):
        update(today=date(2026, 12, 10), tickers=["TATA"], db_path=tmp_path / db,
               prices_csv_path=path, flags_path=tmp_path / "flags.csv")
        stored = pd.read_csv(path)
        assert stored["close"].tolist() == [100, 100, 100]
        assert stored["volume"].tolist() == [5000, 5000, 5000]
        assert pd.read_csv(path.with_suffix(".actions.csv"))["ratio"].tolist() == [5.]


def test_invalid_bars_are_logged_without_overwriting_valid_prices(tmp_path):
    valid = dict(date="2026-12-01", ticker="TCS", open=10, high=11, low=9, close=10, volume=1)
    rows = [valid, dict(valid, high=8), dict(valid, close=12), dict(valid, low=11),
            dict(valid, high=float("inf")), dict(valid, volume=float("inf"))]
    path = tmp_path / "prices.csv"
    flags = tmp_path / "flags.csv"
    update(today=date(2026, 12, 1), tickers=["TCS"], db_path=tmp_path / "data.db",
           prices_csv_path=path, flags_path=flags, fetcher=lambda *_: pd.DataFrame(rows))
    assert pd.read_csv(path).to_dict("records") == [valid]
    assert {"ohlc_bounds", "missing_ohlc", "missing_volume"} <= set(pd.read_csv(flags)["check"])


def test_full_build_restores_adjusted_snapshot_and_split_ledger(tmp_path, monkeypatch):
    from data import build_all
    from data.store import get_applied_corporate_actions

    db = tmp_path / "prices.db"
    csv_path = tmp_path / "prices.csv"
    flags = tmp_path / "flags.csv"
    for name, value in (("DB_PATH", db), ("PRICES_CSV_PATH", csv_path), ("FLAGS_CSV_PATH", flags)):
        monkeypatch.setattr(build_all, name, value)
    monkeypatch.setattr(build_all, "load_tickers", lambda _: ["TATA"])
    bar = dict(ticker="TATA", open=100., high=101., low=99., close=100., volume=5000.)
    data = pd.DataFrame([dict(bar, date="2026-12-01"), dict(bar, date="2026-12-10")])
    data["Stock Splits"] = [0., 5.]
    monkeypatch.setattr(build_all, "download_stocks_yfinance", lambda *a, **kw: data.copy())
    build_all.build_all()
    assert get_applied_corporate_actions(db)["ratio"].tolist() == [5.]
    update(today=date(2026, 12, 11), tickers=["TATA"], db_path=tmp_path / "fresh.db",
           prices_csv_path=csv_path, flags_path=flags, fetcher=lambda *_: data.iloc[1:])
    assert pd.read_csv(csv_path)["close"].tolist() == [100., 100.]
