"""Rebuild the account solely from exported files using independent arithmetic."""

import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from backtester.data_loader import PriceBar
from backtester.engine import run_backtest
from backtester.export import export_run


def read_rows(directory, name):
    with (directory / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def replay(directory):
    """Ignore unfilled orders and recompute every close without any engine objects."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    daily = read_rows(directory, "daily.csv")
    positions = defaultdict(dict)
    fills = defaultdict(list)
    seen = set()
    for row in read_rows(directory, "ledger.csv"):
        assert row["order_id"] and row["order_id"] not in seen
        seen.add(row["order_id"])
        assert row["decision_phase"] == "close"
        if row["status"] == "filled":
            assert row["decision_date"] < row["fill_date"] == row["attempt_date"]
            assert row["fill_phase"] == row["attempt_phase"] == "open"
            assert row["reason"] == ""
            fills[row["fill_date"]].append(row)
        else:
            assert row["status"] in {"rejected", "expired"} and row["reason"]
            assert row["fill_date"] == row["fill_phase"] == row["execution_price"] == ""
            assert D(row["fee"]) == 0
    for row in read_rows(directory, "positions.csv"):
        assert row["mark_date"] == row["date"]
        assert row["ticker"] not in positions[row["date"]]
        positions[row["date"]][row["ticker"]] = row

    with localcontext(prec=100):
        cash = initial = previous = D(manifest["config"]["starting_cash"])
        total = D(0)
        shares = {}
        for day in daily:
            fees = D(0)
            for fill in fills.pop(day["date"], []):
                ticker = fill["ticker"]
                assert fill["side"] in {"BUY", "SELL"}
                change = int(fill["quantity"]) * (1 if fill["side"] == "BUY" else -1)
                fees += D(fill["fee"])
                cash -= change * D(fill["execution_price"]) + D(fill["fee"])
                shares[ticker] = shares.get(ticker, 0) + change
                assert cash >= 0 and shares[ticker] >= 0
                if not shares[ticker]:
                    del shares[ticker]
            marks = positions.pop(day["date"], {})
            assert shares == {ticker: int(row["quantity"]) for ticker, row in marks.items()}
            market = D(0)
            for ticker, row in marks.items():
                value = shares[ticker] * D(row["mark"])
                assert value == D(row["market_value"])
                market += value
            equity = cash + market
            assert cash == D(day["cash"])
            assert market == D(day["market_value"])
            assert equity == D(day["equity"])
            assert equity - previous == D(day["daily_pnl"])
            assert equity - initial == D(day["cumulative_pnl"])
            assert fees == D(day["fees"])
            if previous:
                expected = (equity - previous) / previous
                assert abs(D(day["daily_return"]) - expected) <= abs(expected) * D("1e-63")
            else:
                assert day["daily_return"] == ""
            total += fees
            previous = equity
    assert not fills and not positions
    assert len(daily) == manifest["sessions"]
    assert total == D(manifest["total_fees"])
    return daily, total


def example(directory, decisions, *, slip=0, fee=0):
    bars = [
        PriceBar(date(2024, 3, 1), "A", D(95), D(102), D(94), D(100), D(1000)),
        PriceBar(date(2024, 3, 4), "A", D(100), D(115), D(90), D(110), D(1000)),
        PriceBar(date(2024, 3, 5), "A", D(120), D(125), D(85), D(90), D(1000)),
    ]

    def factory():
        script = iter(decisions)
        return lambda context: next(script)

    run = run_backtest(
        bars, factory, starting_cash=D("1000"), lookback=2,
        slippage_bps=slip, fee_bps=fee, strategy_id="scripted-example",
    )
    export_run(run, directory)


@pytest.mark.parametrize(
    "slip, fee, second, final, fees",
    [(0, 0, "1050", "1100", "0"), (10, 25, "1048.24875", "1096.15025", "2.74975")],
)
def test_reload_three_sessions_and_reconcile(tmp_path, slip, fee, second, final, fees):
    directory = tmp_path / "three"
    example(directory, [{"A": 0.5}, {}, {"A": 1}], slip=slip, fee=fee)
    daily, total = replay(directory)
    assert [row["date"] for row in daily] == ["2024-03-01", "2024-03-04", "2024-03-05"]
    assert [D(row["equity"]) for row in daily] == [1000, D(second), D(final)]
    assert total == D(fees)
    position, = read_rows(directory, "positions.csv")
    assert (position["date"], position["ticker"], position["quantity"]) == ("2024-03-04", "A", "5")
    assert D(position["mark"]) == 110
    buy, sell, expired = read_rows(directory, "ledger.csv")
    assert (buy["decision_date"], buy["fill_date"], buy["side"]) == ("2024-03-01", "2024-03-04", "BUY")
    assert (sell["decision_date"], sell["fill_date"], sell["side"]) == ("2024-03-04", "2024-03-05", "SELL")
    assert expired["status"] == "expired"
    assert expired["attempt_date"] == expired["attempt_phase"] == ""
    assert expired["decision_date"] == "2024-03-05"
    assert expired["quantity"] == "12"


def test_gap_rejection_preserves_cash_and_the_existing_five_shares(tmp_path):
    directory = tmp_path / "gap"
    # The first buy costs 500 + 25. Equity 1025 at 110 targets nine shares.
    # Four more at 120 would cost 480 + 24, above the remaining 475.
    example(directory, [{"A": 0.5}, {"A": 1}, None], fee=500)
    daily, total = replay(directory)
    assert [D(row["cash"]) for row in daily] == [1000, 475, 475]
    assert [D(row["equity"]) for row in daily] == [1000, 1025, 925]
    assert [row["quantity"] for row in read_rows(directory, "positions.csv")] == ["5", "5"]
    assert total == 25
    _, rejected = read_rows(directory, "ledger.csv")
    assert rejected["status"] == "rejected"
    assert rejected["reason"] == "insufficient cash including fee"
    assert (rejected["attempt_date"], rejected["attempt_phase"]) == ("2024-03-05", "open")


def test_replay_cash_only_days_without_ledger_rows(tmp_path):
    directory = tmp_path / "cash"
    example(directory, [None, None, None])
    daily, total = replay(directory)
    assert [D(row["equity"]) for row in daily] == [1000, 1000, 1000]
    assert total == 0
    assert read_rows(directory, "ledger.csv") == []
    assert read_rows(directory, "positions.csv") == []
