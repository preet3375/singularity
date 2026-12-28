"""Offline scenarios with synthetic prices and hand-calculated balances."""

import csv
import json
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from backtester import benchmark, runner


CSV = str(Path(__file__).parent / "fixtures" / "single_ticker.csv")
OPTIONS = [
    "--data-kind", "synthetic", "--cash", "1000", "--lookback", "2",
    "--slippage-bps", "0", "--fee-bps", "0",
]
TRADE = ["--case", "trade", CSV, "2024-02-29", "2024-03-01", "equal90"]
IDLE = ["--case", "idle", CSV, "2024-02-28", "2024-03-01", "cash"]


def _table(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def test_mixed_batch_cli_keeps_both_successes_isolated(tmp_path):
    # The middle case buys A before losing its closing mark on the third day.
    broken = tmp_path / "gap.csv"
    broken.write_text(
        "date,ticker,open,high,low,close,volume\n"
        "2024-02-28,A,100,100,100,100,50\n"
        "2024-02-29,A,100,100,100,100,50\n"
        "2024-03-01,B,100,100,100,100,50\n", encoding="utf-8",
    )
    bad = ["--case", "gap", str(broken), "2024-02-28", "2024-03-01", "equal90"]
    out = tmp_path / "mixed batch"
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "backtester.runner", "--output", str(out),
         *OPTIONS, *TRADE, *bad, *IDLE],
        cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
    )
    assert proc.returncode == 1 and proc.stderr == ""
    reports = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [(r["id"], r["status"]) for r in reports] == [
        ("trade", "success"), ("gap", "failure"), ("idle", "success"),
    ]
    assert all(r["data_kind"] == "synthetic" for r in reports)
    assert "A: missing close on 2024-03-01" in reports[1]["reason"]
    assert {p.name for p in out.iterdir()} == {"trade", "idle"}
    assert reports[0]["rows"] == reports[0]["sessions"] == 2
    assert reports[0]["fills"] == 1
    assert Decimal(reports[0]["final_equity"]) == Decimal("1112.50")
    first, last = _table(out / "trade" / "daily.csv")
    assert [first["date"], last["date"]] == ["2024-02-29", "2024-03-01"]
    assert Decimal(last["cash"]) == 100
    assert Decimal(last["equity"]) == 100 + 90 * Decimal("11.25")
    assert _table(out / "trade" / "positions.csv")[0]["quantity"] == "90"
    assert _table(out / "idle" / "ledger.csv") == []
    assert _table(out / "idle" / "positions.csv") == []
    assert [Decimal(r["cash"]) for r in _table(out / "idle" / "daily.csv")] == [1000] * 3

    alone = tmp_path / "alone"
    assert runner.main(["--output", str(alone), *OPTIONS, *TRADE, *IDLE]) == 0
    for case in ("trade", "idle"):
        for name in ("manifest.json", "daily.csv", "positions.csv", "ledger.csv"):
            assert (out / case / name).read_bytes() == (alone / case / name).read_bytes()


def test_costs_and_scenario_metadata(tmp_path, capsys):
    args = [*OPTIONS, "--output", str(tmp_path), *TRADE]
    args[args.index("--slippage-bps") + 1] = "10"
    args[args.index("--fee-bps") + 1] = "5"
    assert runner.main(args) == 0
    # 90 shares at 10.01, plus 0.45045 fees. Market value 1012.50.
    assert Decimal(json.loads(capsys.readouterr().out)["final_equity"]) == Decimal("1111.14955")
    manifest = json.loads((tmp_path / "trade" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["scenario"] == {
        "id": "trade", "data_kind": "synthetic", "start": "2024-02-29", "end": "2024-03-01",
    }
    assert manifest["config"]["strategy_id"] == "equal90"
    assert Decimal(manifest["total_fees"]) == Decimal("0.45045")


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("--cash", "NaN", "cash"),
    ("--cash", "0", "positive"),
    ("--lookback", "1.5", "lookback"),
    ("--fee-bps", "10000", "fee_bps"),
    ("--slippage-bps", "-1", "slippage_bps"),
    ("--fee-bps", "oops", "fee_bps"),
    ("id", "../outside", "case ID"),
    ("csv", "missing.csv", "missing.csv"),
    ("start", "20240228", "YYYY-MM-DD"),
    ("start", "2024-03-02", "after end"),
    ("strategy", "unknown", "strategy"),
])
def test_invalid_inputs_fail_even_without_trading(tmp_path, capsys, field, value, reason):
    args = [*OPTIONS, "--output", str(tmp_path), *IDLE]
    fields = ["id", "csv", "start", "end", "strategy"]
    index = args.index(field) + 1 if field.startswith("--") else fields.index(field) - 5
    args[index] = value
    assert runner.main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "failure" and reason in report["reason"]
    assert not list(tmp_path.iterdir())


def test_empty_date_range_is_a_case_failure(tmp_path, capsys):
    case = ["--case", "empty", CSV, "2024-02-01", "2024-02-02", "cash"]
    assert runner.main([*OPTIONS, "--output", str(tmp_path), *case]) == 1
    assert "no observations" in json.loads(capsys.readouterr().out)["reason"]


def test_duplicate_id_and_existing_output_are_preserved(tmp_path, capsys):
    args = [*OPTIONS, "--output", str(tmp_path)]
    assert runner.main([*args, *TRADE, "--case", "TRADE", *IDLE[2:]]) == 1
    good, duplicate = map(json.loads, capsys.readouterr().out.splitlines())
    assert good["status"] == "success" and "duplicate" in duplicate["reason"]
    daily = tmp_path / "trade" / "daily.csv"
    original = daily.read_bytes()
    assert runner.main([*args, "--case", "trade", *IDLE[2:]]) == 1
    assert "already exists" in json.loads(capsys.readouterr().out)["reason"]
    assert daily.read_bytes() == original


def test_synthetic_workload_is_repeatable_and_rectangular(tmp_path):
    path = tmp_path / "synthetic.csv"
    assert benchmark.generate(path) == (date(2020, 1, 6), date(2024, 10, 18), 37500)
    other = tmp_path / "copy.csv"
    benchmark.generate(other)
    assert path.read_bytes() == other.read_bytes()
    rows = _table(path)
    days = {date.fromisoformat(r["date"]) for r in rows}
    assert len(days) == 1250 and all(day.weekday() < 5 for day in days)
    assert len({r["ticker"] for r in rows}) == 30
    assert len(rows) == len({(r["date"], r["ticker"]) for r in rows}) == 37500
