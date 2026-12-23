"""Hand-calculated daily equity, return and missing-mark examples."""

from dataclasses import FrozenInstanceError, replace
from datetime import date
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from backtester.data_loader import PriceBar, load_prices
from backtester.history import DecisionContext, decision_contexts
from backtester.portfolio import Fill, Portfolio
from backtester.valuation import MissingValuationError, value_portfolio


DAY1 = date(2024, 2, 28)
DAY2 = date(2024, 2, 29)
DAY3 = date(2024, 3, 1)


def close(day: date, **marks: str) -> DecisionContext:
    """Synthetic flat sessions. Each supplied price is a known close."""
    bars = []
    for ticker, text in marks.items():
        price = D(text)
        bars.append(PriceBar(day, ticker, price, price, price, price, D("100")))
    return next(decision_contexts(bars, lookback=1))


def test_first_mark_and_next_day_loss_use_different_bases() -> None:
    portfolio = Portfolio(D("1000"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 5, D("100"), D("0")))
    first = value_portfolio(portfolio, close(DAY1, AAA="110"))
    assert first.date == DAY1
    assert first.cash == D("500")
    assert first.market_value == D("550")
    assert first.equity == D("1050")
    assert first.cumulative_pnl == D("50")
    assert first.daily_return == D("0.05")

    second = value_portfolio(portfolio, close(DAY2, AAA="89"), previous=first)
    assert second.equity == D("945")
    assert second.cumulative_pnl == D("-55")
    assert second.daily_return == D("-0.10")  # Loss of 105 against 1050.


def test_cash_only_needs_no_mark() -> None:
    snapshot = value_portfolio(Portfolio(D("500")), close(DAY1, OTHER="99"))
    assert snapshot.positions == ()
    assert snapshot.market_value == D("0")
    assert snapshot.equity == snapshot.cash == D("500")
    assert snapshot.cumulative_pnl == snapshot.daily_return == D("0")


def test_two_tickers_use_their_own_marks_and_ignore_unheld_symbols() -> None:
    portfolio = Portfolio(D("1000"))
    portfolio.apply_fill(Fill("F001", "BBB", "BUY", 3, D("40"), D("0")))
    portfolio.apply_fill(Fill("F002", "AAA", "BUY", 2, D("100"), D("0")))
    context = close(DAY1, BBB="35", AAA="112.50", OTHER="999")
    snapshot = value_portfolio(portfolio, context)
    assert [(p.ticker, p.quantity, p.market_value) for p in snapshot.positions] == [
        ("AAA", 2, D("225")),
        ("BBB", 3, D("105")),
    ]
    assert snapshot.cash == D("680")
    assert snapshot.market_value == D("330")
    assert snapshot.equity == D("1010")
    assert snapshot.cumulative_pnl == D("10")
    assert snapshot.daily_return == D("0.01")


def test_fees_count_once_and_earlier_snapshot_survives_sale() -> None:
    portfolio = Portfolio(D("1000"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 5, D("100"), D("2")))
    context = close(DAY1, AAA="110")
    first = value_portfolio(portfolio, context)
    assert first == value_portfolio(portfolio, context)
    assert portfolio.cash == D("498")
    assert len(portfolio.fills) == 1
    portfolio.apply_fill(Fill("F002", "AAA", "SELL", 5, D("120"), D("2")))
    sold = value_portfolio(portfolio, close(DAY2, BBB="35"), previous=first)
    assert sold.positions == ()
    assert sold.equity == sold.cash == D("1096")
    assert sold.cumulative_pnl == D("96")
    assert first.cash == D("498")
    assert first.equity == D("1048")
    assert first.cumulative_pnl == D("48")
    assert first.daily_return == D("0.048")
    assert first.positions[0].quantity == 5
    assert first.positions[0].mark == D("110")
    with pytest.raises(FrozenInstanceError):
        first.cash = D("0")
    with pytest.raises(FrozenInstanceError):
        first.positions[0].quantity = 0


def test_missing_close_is_strict_by_default_and_stale_only_by_request() -> None:
    bars = load_prices(Path(__file__).parent / "fixtures" / "missing_bar.csv")
    day1, gap, day3 = decision_contexts(bars, lookback=1)
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("F001", "BBB", "BUY", 2, D("20"), D("0")))
    first = value_portfolio(portfolio, day1)
    with pytest.raises(MissingValuationError, match="BBB.*2024-02-29"):
        value_portfolio(portfolio, gap, previous=first)
    stale = value_portfolio(portfolio, gap, previous=first, allow_stale=True)
    assert stale.stale_symbols == ("BBB",)
    assert stale.positions[0].mark_date == DAY1
    assert stale.positions[0].mark == D("21")
    assert stale.equity == D("102")
    assert stale.daily_return == D("0")
    assert gap.history.trailing("BBB", 1)[0].date == DAY1
    assert len(portfolio.fills) == 1
    fresh = value_portfolio(portfolio, day3, previous=stale)
    assert fresh.stale_symbols == ()
    assert fresh.equity == D("106")
    assert stale.stale_symbols == ("BBB",)


def test_absent_symbol_has_no_fallback_even_with_stale_enabled() -> None:
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("F001", "BBB", "BUY", 1, D("20"), D("0")))
    with pytest.raises(MissingValuationError, match="BBB.*2024-02-28"):
        value_portfolio(portfolio, close(DAY1, AAA="50"), allow_stale=True)


def test_future_close_and_open_context_are_unusable() -> None:
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 1, D("20"), D("0")))
    future = close(DAY3, AAA="45")
    with pytest.raises(MissingValuationError, match="AAA"):
        value_portfolio(portfolio, replace(future, clock=DAY1), allow_stale=True)
    with pytest.raises(ValueError, match="close context"):
        value_portfolio(portfolio, replace(future, phase="open"))


def test_zero_base_returns_none_and_total_loss_is_minus_one() -> None:
    context = close(DAY1, BBB="10")
    assert value_portfolio(Portfolio(D("0")), context).daily_return is None
    portfolio = Portfolio(D("1"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 1, D("1"), D("0")))
    portfolio.apply_fill(Fill("F002", "AAA", "SELL", 1, D("1"), D("1")))
    loss = value_portfolio(portfolio, context)
    assert loss.equity == D("0")
    assert loss.daily_return == D("-1")
    later = value_portfolio(portfolio, close(DAY2, BBB="12"), previous=loss)
    assert later.daily_return is None
    assert later.cumulative_pnl == D("-1")


def test_nonterminating_return_does_not_round_money_or_change_caller_precision() -> None:
    portfolio = Portfolio(D("3"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 1, D("1"), D("0")))
    with localcontext(prec=3) as caller:
        snapshot = value_portfolio(portfolio, close(DAY1, AAA="2"))
        assert caller.prec == 3
    assert snapshot.equity == D("4")
    assert snapshot.daily_return == D("0." + "3" * 64)


def test_previous_snapshot_must_be_earlier_and_have_same_starting_cash() -> None:
    portfolio = Portfolio(D("1000"))
    previous = value_portfolio(portfolio, close(DAY2, AAA="10"))
    for day in (DAY1, DAY2):
        with pytest.raises(ValueError, match="precede"):
            value_portfolio(portfolio, close(day, AAA="10"), previous=previous)
    with pytest.raises(ValueError, match="starting capital"):
        value_portfolio(Portfolio(D("1")), close(DAY3, AAA="10"), previous=previous)


@pytest.mark.parametrize("bad_mark", ["0", "-1", "NaN", "Infinity"])
def test_invalid_marks_cannot_value_a_holding(bad_mark: str) -> None:
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 1, D("20"), D("0")))
    with pytest.raises(ValueError, match="AAA close"):
        value_portfolio(portfolio, close(DAY1, AAA=bad_mark))
