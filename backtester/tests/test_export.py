"""Run identity, export precision and filesystem behavior."""

import csv
import hashlib
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from backtester.data_loader import PriceBar
from backtester.engine import run_backtest
from backtester.export import export_run


BAR = PriceBar(date(2024, 3, 1), "A", D("95"), D("102"), D("94"), D("100"), D("1000"))
OPTIONS = dict(starting_cash=D("1000"), lookback=2, slippage_bps=0, fee_bps=0)


def hold():
    return lambda context: None


def test_hash_and_config_follow_the_consumed_stream(tmp_path):
    expected = b'["2024-03-01","A","95","102","94","100","1000"]\n'
    run = run_backtest(iter([BAR]), hold, strategy_id="hold-v1", **OPTIONS)
    out = export_run(run, tmp_path / "one")
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["input_sha256"] == run.input_sha256 == hashlib.sha256(expected).hexdigest()
    assert manifest["config"] == {
        "strategy_id": "hold-v1", "starting_cash": "1000", "lookback": 2,
        "slippage_bps": "0", "fee_bps": "0",
    }
    assert manifest["assumptions"]["precision_digits"] == 64
    assert manifest["sessions"] == 1
    changed = run_backtest([replace(BAR, volume=D("999"))], hold, **OPTIONS)
    assert changed.input_sha256 != run.input_sha256
    assert changed.daily == run.daily


def test_no_trades_keep_headers_and_zero_base_is_blank(tmp_path):
    run = run_backtest([BAR], hold, **dict(OPTIONS, starting_cash=D("0")))
    out = export_run(run, tmp_path / "hold")
    assert (out / "ledger.csv").read_bytes() == (
        b"decision_date,decision_phase,attempt_date,attempt_phase,fill_date,fill_phase,"
        b"order_id,ticker,side,quantity,execution_price,fee,status,reason\n"
    )
    assert (out / "positions.csv").read_bytes() == b"date,ticker,quantity,mark_date,mark,market_value\n"
    with (out / "daily.csv").open(encoding="utf-8", newline="") as f:
        row, = csv.DictReader(f)
    assert row["daily_return"] == ""
    assert D(row["cash"]) == D(row["equity"]) == D(row["fees"]) == 0


def test_empty_feed_exports_header_only_tables_and_preserves_initial_cash(tmp_path):
    out = export_run(run_backtest([], hold, **OPTIONS), tmp_path / "empty")
    for name in ("daily.csv", "ledger.csv", "positions.csv"):
        assert len((out / name).read_bytes().splitlines()) == 1
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["sessions"] == 0
    assert manifest["config"]["starting_cash"] == "1000"
    assert manifest["input_sha256"] == hashlib.sha256(b"").hexdigest()


def test_repeatable_bytes_sub_paise_values_and_no_overwrite(tmp_path):
    bars = [
        replace(BAR, volume=D("1E+3")),
        replace(BAR, date=date(2024, 3, 4), close=D("99.12345678901234567890123456789")),
    ]

    def factory():
        decisions = iter([{"A": D("0.5")}, None])
        return lambda context: next(decisions)

    def run():
        return run_backtest(iter(bars), factory, **dict(OPTIONS, fee_bps=D("0.25")))

    first = export_run(run(), tmp_path / "nested" / "first")
    original = {path.name: path.read_bytes() for path in first.iterdir()}
    assert set(original) == {"daily.csv", "positions.csv", "ledger.csv", "manifest.json"}
    with localcontext(prec=3, capitals=0):
        second = export_run(run(), tmp_path / "second")
    assert {path.name: path.read_bytes() for path in second.iterdir()} == original
    assert b"99.12345678901234567890123456789" in original["positions.csv"]
    assert D(json.loads(original["manifest.json"])["total_fees"]) == D("0.011875")
    with pytest.raises(FileExistsError):
        export_run(run_backtest([], hold, **OPTIONS), first)
    assert {path.name: path.read_bytes() for path in first.iterdir()} == original
