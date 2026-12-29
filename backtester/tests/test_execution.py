"""Independent price, timing and fee checks for single opening events."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from backtester.data_loader import PriceBar, load_prices
from backtester.execution import CloseOrder, OpeningEvent, Rejection, execute_at_open
from backtester.history import decision_contexts
from backtester.portfolio import Fill, Portfolio


FIXTURES = Path(__file__).parent / "fixtures"
FRIDAY = date(2024, 3, 8)
MONDAY = date(2024, 3, 11)
TUESDAY = date(2024, 3, 12)
ORDER = CloseOrder("O1", FRIDAY, "AAA", "BUY", 3)
OPEN = OpeningEvent(FRIDAY, MONDAY, "AAA", D("100"))


@pytest.mark.parametrize(
    "side, price, fee",
    [("BUY", "100.10", "0.75075"), ("SELL", "99.90", "0.74925")],
)
def test_close_cannot_affect_price_or_fee(side, price, fee):
    # Three shares at 25 bps cost one four-hundredth of 300.30 or 299.70.
    order = replace(ORDER, side=side)
    bar = PriceBar(MONDAY, "AAA", D("100"), D("120"), D("80"), D("90"), D("50"))
    for current in (bar, replace(bar, close=D("115"))):
        event = OpeningEvent(FRIDAY, current.date, current.ticker, current.open)
        result = execute_at_open(order, event, slippage_bps=10, fee_bps=25)
        assert result == Fill("O1", "AAA", side, 3, D(price), D(fee))


def test_gap_after_holiday_uses_actual_open_and_zero_costs():
    # Monday is absent from this synthetic market calendar.
    event = OpeningEvent(FRIDAY, TUESDAY, "AAA", D("126.875"))
    assert execute_at_open(ORDER, event, slippage_bps=0, fee_bps=0) == Fill(
        "O1", "AAA", "BUY", 3, D("126.875"), D("0")
    )


def test_close_context_cannot_execute_and_overnight_gap_changes_fill():
    bars = load_prices(FIXTURES / "single_ticker.csv")
    decision = next(decision_contexts(bars, lookback=1))
    assert decision.phase == "close"
    assert decision.history.trailing("AAA", 1)[0].close == D("10.123456789012345678901234567890")
    order = replace(ORDER, decision_date=decision.clock)
    assert execute_at_open(order, decision, slippage_bps=0, fee_bps=0) == Rejection(
        "no eligible opening event"
    )
    next_bar = bars[1]
    event = OpeningEvent(decision.clock, next_bar.date, next_bar.ticker, next_bar.open)
    assert execute_at_open(order, event, slippage_bps=0, fee_bps=0) == Fill(
        "O1", "AAA", "BUY", 3, D("10.25"), D("0")
    )


def test_missing_ticker_expires_even_if_it_returns_next_day():
    bars = load_prices(FIXTURES / "missing_bar.csv")
    first, second, third = sorted({bar.date for bar in bars})
    prices = {bar.date: bar.open for bar in bars if bar.ticker == "BBB"}
    order = CloseOrder("B1", first, "BBB", "BUY", 1)
    missing = OpeningEvent(first, second, "BBB", prices.get(second))
    later = OpeningEvent(second, third, "BBB", prices[third])
    assert execute_at_open(order, missing, slippage_bps=0, fee_bps=0) == Rejection(
        "missing opening bar for BBB on 2024-02-29"
    )
    assert execute_at_open(order, later, slippage_bps=0, fee_bps=0) == Rejection(
        "opening is not the next market session"
    )


@pytest.mark.parametrize(
    "event, reason",
    [
        (None, "no eligible opening event"),
        (replace(OPEN, session=FRIDAY), "after the decision"),
        (replace(OPEN, session=date(2024, 3, 7)), "after the decision"),
        (replace(OPEN, previous_session=MONDAY), "next market session"),
        (replace(OPEN, ticker="BBB"), "ticker"),
        (replace(OPEN, session=datetime(2024, 3, 11)), "session dates"),
    ],
)
def test_rejects_same_day_early_or_unrelated_events(event, reason):
    result = execute_at_open(ORDER, event, slippage_bps=0, fee_bps=0)
    assert isinstance(result, Rejection) and reason in result.reason


def test_fractional_bps_are_exact_and_settlement_is_separate():
    portfolio = Portfolio(D("1000"))
    with localcontext(prec=3):
        fill = execute_at_open(ORDER, OPEN, slippage_bps=D("2.5"), fee_bps=D("0.5"))
        assert fill == Fill("O1", "AAA", "BUY", 3, D("100.025"), D("0.01500375"))
        assert execute_at_open(ORDER, OPEN, slippage_bps=D("2.5"), fee_bps=D("0.5")) == fill
        assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("1000"), {}, ())
        portfolio.apply_fill(fill)
        assert portfolio.cash == D("699.90999625")
        assert portfolio.positions == {"AAA": 3}


@pytest.mark.parametrize("field", ["fee_bps", "slippage_bps"])
@pytest.mark.parametrize("bad", [D("-0.1"), 10_000, D("NaN"), D("Infinity"), True, 1.5])
def test_invalid_rates_are_rejected(field, bad):
    rates = {"fee_bps": 0, "slippage_bps": 0, field: bad}
    result = execute_at_open(ORDER, OPEN, **rates)
    assert isinstance(result, Rejection) and field in result.reason


@pytest.mark.parametrize("bad", [D("0"), D("-1"), D("NaN"), D("Infinity"), 100.0])
def test_invalid_open_is_rejected(bad):
    result = execute_at_open(ORDER, replace(OPEN, open_price=bad), slippage_bps=0, fee_bps=0)
    assert isinstance(result, Rejection) and "open_price" in result.reason


@pytest.mark.parametrize(
    "field, bad",
    [
        ("order_id", ""),
        ("side", "HOLD"),
        ("quantity", True),
        ("quantity", 0),
        ("quantity", D("1.5")),
        ("decision_date", "2024-03-08"),
    ],
)
def test_invalid_order_cannot_produce_fill(field, bad):
    order = replace(ORDER, **{field: bad})
    assert isinstance(execute_at_open(order, OPEN, slippage_bps=0, fee_bps=0), Rejection)


@pytest.mark.parametrize(
    "opening, slip, fee",
    [
        (D("1." + "2" * 64), 0, 0),  # Input has 65 significant digits.
        (D("100"), D("1e-65"), 0),  # Adding the slip would lose it.
        (D("9" * 64), 0, 0),  # Three-share notional needs 65 digits.
        (D("1"), 0, D("3." + "9" * 63)),  # Fee product would round.
    ],
)
def test_precision_loss_rejects_entire_execution(opening, slip, fee):
    result = execute_at_open(
        ORDER, replace(OPEN, open_price=opening), slippage_bps=slip, fee_bps=fee
    )
    assert isinstance(result, Rejection) and "precision" in result.reason
