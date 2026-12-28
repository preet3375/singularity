"""Scripted decisions and hand-calculated outcomes for the local run loop."""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from backtester.data_loader import PriceBar
from backtester.engine import run_backtest
from backtester.execution import Rejection
from backtester.valuation import MissingValuationError


FRI, MON, TUE = date(2024, 3, 1), date(2024, 3, 4), date(2024, 3, 5)
BARS = (
    PriceBar(FRI, "A", D("95"), D("102"), D("94"), D("100"), D("1000")),
    PriceBar(MON, "A", D("100"), D("115"), D("90"), D("110"), D("1000")),
    PriceBar(TUE, "A", D("120"), D("125"), D("85"), D("90"), D("1000")),
)
SETTINGS = dict(starting_cash=D("1000"), lookback=2, slippage_bps=0, fee_bps=0)


def scripted(*decisions):
    def factory():
        remaining = iter(decisions)
        return lambda context: next(remaining)

    return factory


def test_three_sessions_trade_only_at_the_following_open():
    run = run_backtest(BARS, scripted({"A": 0.5}, {}, None), **SETTINGS)
    first, second, third = run.sessions
    assert [d.snapshot.date for d in run.sessions] == [FRI, MON, TUE]
    assert [d.snapshot.cash for d in run.sessions] == [1000, 500, 1100]
    assert [d.snapshot.equity for d in run.sessions] == [1000, 1050, 1100]
    assert [d.snapshot.cumulative_pnl for d in run.sessions] == [0, 50, 100]
    assert first.opening_results == ()
    assert first.snapshot.positions == third.snapshot.positions == ()
    assert second.snapshot.positions[0].quantity == 5
    assert second.snapshot.positions[0].mark == 110
    assert second.opening_results[0].order == first.queued[0]
    assert third.opening_results[0].order == second.queued[0]
    assert [o.decision_date for o in (first.queued[0], second.queued[0])] == [FRI, MON]
    assert [(f.side, f.quantity, f.price, f.fee) for f in run.fills] == [
        ("BUY", 5, 100, 0), ("SELL", 5, 120, 0),
    ]
    assert run.rejections == run.expired_orders == ()


def test_final_close_buy_expires_without_an_opening_attempt():
    run = run_backtest(BARS, scripted(None, None, {"A": 1}), **SETTINGS)
    order, = run.expired_orders
    assert (order.decision_date, order.side, order.quantity) == (TUE, "BUY", 11)
    assert run.fills == run.rejections == ()
    assert run.sessions[-1].snapshot.equity == 1000
    assert run.sessions[-1].snapshot.positions == ()


def test_final_exit_expires_and_holding_keeps_its_last_mark():
    run = run_backtest(BARS[:2], scripted({"A": 0.5}, {}), **SETTINGS)
    assert len(run.fills) == 1
    assert run.expired_orders[0].side == "SELL"
    assert run.sessions[-1].snapshot.market_value == 550
    assert run.sessions[-1].snapshot.cash == 500


def test_no_trade_keeps_virtual_cash_and_no_orders():
    run = run_backtest(iter(BARS), scripted(None, None, None), **SETTINGS)
    assert [day.snapshot.equity for day in run.sessions] == [1000, 1000, 1000]
    assert all(day.queued == day.opening_results == () for day in run.sessions)
    assert run.fills == run.rejections == run.expired_orders == ()


def test_repeated_runs_reset_strategy_positions_and_pending_orders():
    factory = scripted({"A": 0.5}, None, {})
    first = run_backtest(BARS, factory, **SETTINGS)
    second = run_backtest(BARS, factory, **SETTINGS)
    assert first == second
    assert first.sessions[0].snapshot.cash == 1000
    assert first.sessions[-1].snapshot.equity == 950
    assert len(first.fills) == len(first.expired_orders) == 1


def test_callback_sees_one_bounded_close_per_date_in_a_single_pass():
    observed = []

    def feed():
        yield BARS[0]
        yield BARS[1]
        assert len(observed) == 1
        yield replace(BARS[1], ticker="B")
        yield BARS[2]

    def observe(context):
        closes = tuple(b.close for b in context.history.trailing("A", 99))
        observed.append((context.clock, context.phase, context.eligible_symbols, closes))
        return None

    run_backtest(feed(), lambda: observe, **SETTINGS)
    assert observed == [
        (FRI, "close", ("A",), (100,)),
        (MON, "close", ("A", "B"), (100, 110)),
        (TUE, "close", ("A", "B"), (110, 90)),
    ]


def test_missing_open_rejects_once_and_never_reuses_a_prior_bar():
    bars = [BARS[0], replace(BARS[1], ticker="B"), BARS[2]]
    run = run_backtest(bars, scripted({"A": 0.5}, None, None), **SETTINGS)
    rejection, = run.rejections
    assert rejection.order == run.sessions[0].queued[0]
    assert rejection.outcome == Rejection("missing opening bar for A on 2024-03-04")
    assert run.sessions[1].opening_results == (rejection,)
    assert run.sessions[2].opening_results == ()
    assert run.fills == run.expired_orders == ()


def test_one_open_can_have_a_fill_and_a_rejection_before_a_new_decision():
    bars = [BARS[0], replace(BARS[0], ticker="B"), BARS[1]]
    run = run_backtest(bars, scripted({"B": 0.5, "A": 0.5}, {}), **SETTINGS)
    first, second = run.sessions
    assert [o.ticker for o in first.queued] == ["A", "B"]
    assert tuple(r.order for r in second.opening_results) == first.queued
    assert run.fills == (second.opening_results[0].outcome,)
    assert run.rejections == (second.opening_results[1],)
    assert run.rejections[0].order.ticker == "B"
    assert second.snapshot.equity == 1050
    assert [(o.ticker, o.side, o.quantity) for o in run.expired_orders] == [("A", "SELL", 5)]


def test_missing_held_close_stops_before_the_strategy_is_called():
    bars = [*BARS[:2], replace(BARS[2], ticker="B")]
    with pytest.raises(MissingValuationError, match="missing close"):
        run_backtest(bars, scripted({"A": 0.5}, None), **SETTINGS)


def test_nonzero_costs_affect_cash_and_equity_once_per_fill():
    settings = dict(SETTINGS, slippage_bps=10, fee_bps=25)
    run = run_backtest(BARS, scripted({"A": 0.5}, {}, None), **settings)
    assert [(f.price, f.fee) for f in run.fills] == [
        (D("100.10"), D("1.25125")), (D("119.88"), D("1.4985")),
    ]
    assert [day.snapshot.equity for day in run.sessions] == [
        D("1000"), D("1048.24875"), D("1096.15025"),
    ]


def test_empty_feed_has_no_sessions_or_orders():
    run = run_backtest([], scripted(), **SETTINGS)
    assert run.sessions == run.fills == run.rejections == run.expired_orders == ()


def test_factory_must_return_a_strategy():
    with pytest.raises(TypeError, match="callable strategy"):
        run_backtest(BARS, lambda: None, **SETTINGS)


@pytest.mark.parametrize("bars", [BARS[::-1], (BARS[0], BARS[0])])
def test_invalid_session_stream_fails(bars):
    with pytest.raises(ValueError, match="date order|duplicate"):
        run_backtest(bars, scripted(None, None, None), **SETTINGS)
