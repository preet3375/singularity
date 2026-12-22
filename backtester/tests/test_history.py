"""Compare everything visible to a callback with hand-written daily observations."""

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from backtester.data_loader import PriceBar, load_prices
from backtester.history import DecisionContext, Phase, decision_contexts


FIXTURES = Path(__file__).parent / "fixtures"
DAY1 = date(2024, 2, 28)
DAY2 = date(2024, 2, 29)
DAY3 = date(2024, 3, 1)

# Expected observations are independent of the loader and history implementation.
B1 = (DAY1, "BBB", 10, 12, 9, 11, Decimal("300.5"))
B2 = (DAY2, "BBB", 11, 13, 10, 12, 310)
B3 = (DAY3, "BBB", 12, 14, 11, 13, 320)
A3 = (DAY3, "AAA", 20, 22, 19, 21, 400)


class Spy:
    def __init__(self) -> None:
        self.observations = []

    def __call__(self, context: DecisionContext) -> None:
        # Ask beyond the configured limit and record values, not live references.
        histories = tuple(
            tuple(
                (b.date, b.ticker, b.open, b.high, b.low, b.close, b.volume)
                for b in context.history.trailing(ticker, 100)
            )
            for ticker in context.eligible_symbols
        )
        self.observations.append(
            (context.clock, context.phase, context.eligible_symbols, histories)
        )


def observe(bars: list[PriceBar], phase: Phase = "close") -> list:
    spy = Spy()
    for context in decision_contexts(bars, lookback=2, phase=phase):
        spy(context)
    return spy.observations


@pytest.fixture
def bars() -> list[PriceBar]:
    return load_prices(FIXTURES / "decision_history.csv")


def test_close_warm_up_and_bounded_history(bars: list[PriceBar]) -> None:
    assert observe(bars) == [
        (DAY1, "close", ("BBB",), ((B1,),)),
        (DAY2, "close", ("BBB",), ((B1, B2),)),
        (DAY3, "close", ("AAA", "BBB"), ((A3,), (B2, B3))),
    ]


def test_first_close_does_not_scan_the_whole_input(bars: list[PriceBar]) -> None:
    def feed() -> Iterator[PriceBar]:
        yield bars[0]
        yield bars[1]  # The date change marks the end of the first session.
        pytest.fail("day 3 was requested before the first decision")

    first = next(decision_contexts(feed(), lookback=2))
    assert first.clock == DAY1
    assert first.history.trailing("BBB", 2) == (bars[0],)


def test_open_only_sees_completed_sessions(bars: list[PriceBar]) -> None:
    assert observe(bars, "open") == [
        (DAY1, "open", (), ()),
        (DAY2, "open", ("BBB",), ((B1,),)),
        (DAY3, "open", ("BBB",), ((B1, B2),)),
    ]
    changed = bars.copy()
    changed[1] = replace(
        bars[1],
        high=Decimal("99"),
        low=Decimal("1"),
        close=Decimal("40"),
        volume=Decimal("999.25"),
    )
    before = observe(bars, "open")
    after = observe(changed, "open")
    assert after[:2] == before[:2]
    assert after[2] != before[2]


def test_day_three_edit_cannot_change_earlier_observations(bars: list[PriceBar]) -> None:
    changed = [*bars[:-1], replace(bars[-1], close=Decimal("13.75"))]
    before = observe(bars)
    after = observe(changed)
    assert before[:2] == after[:2] == observe(bars[:2])
    assert before[2] != after[2]
    assert observe(bars, "open") == observe(changed, "open")


def test_future_ticker_is_indistinguishable_from_unknown(bars: list[PriceBar]) -> None:
    first, second, third = decision_contexts(bars, lookback=1)
    for context in (first, second):
        assert context.eligible_symbols == ("BBB",)
        assert context.history.trailing("AAA", 5) == ()
        assert context.history.trailing("UNKNOWN", 5) == ()
        assert "AAA" not in repr(context)
    assert third.eligible_symbols == ("AAA", "BBB")
    assert third.history.trailing("AAA", 5) == (bars[2],)
    assert third.history.trailing("BBB", 5) == (bars[3],)


def test_saved_snapshot_cannot_change_when_time_advances(bars: list[PriceBar]) -> None:
    stream = decision_contexts(bars, lookback=2)
    first = next(stream)
    spy = Spy()
    spy(first)
    second, third = stream
    assert second.history.trailing("BBB", 1) == (bars[1],)
    assert third.history.trailing("BBB", 2) == (bars[1], bars[3])
    bars.clear()
    spy(first)
    assert spy.observations == [(DAY1, "close", ("BBB",), ((B1,),))] * 2

    with pytest.raises(FrozenInstanceError):
        first.clock = DAY3
    with pytest.raises(FrozenInstanceError):
        first.history.symbols = ()
    visible = first.history.trailing("BBB", 2)
    with pytest.raises(TypeError):
        visible[0] = visible[0]
    with pytest.raises(FrozenInstanceError):
        visible[0].close = Decimal("99")


def test_missing_session_does_not_add_or_erase_a_bar() -> None:
    bars = load_prices(FIXTURES / "missing_bar.csv")
    _, second, third = decision_contexts(bars, lookback=2)
    assert second.eligible_symbols == ("AAA", "BBB")
    assert [bar.date for bar in second.history.trailing("BBB", 2)] == [DAY1]
    assert [bar.date for bar in third.history.trailing("BBB", 2)] == [DAY1, DAY3]


@pytest.mark.parametrize("count", [0, -1, True, 1.5])
def test_invalid_bounds_are_rejected(bars: list[PriceBar], count: int) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        list(decision_contexts(bars, lookback=count))
    first = next(decision_contexts(bars, lookback=1))
    with pytest.raises(ValueError, match="positive integer"):
        first.history.trailing("BBB", count)


def test_invalid_phase_or_input_order_fails(bars: list[PriceBar]) -> None:
    with pytest.raises(ValueError, match="phase"):
        list(decision_contexts(bars, lookback=1, phase="noon"))
    with pytest.raises(ValueError, match="date order"):
        list(decision_contexts(reversed(bars), lookback=1))
    with pytest.raises(ValueError, match="duplicate date/ticker"):
        list(decision_contexts([bars[0], bars[0]], lookback=1))
