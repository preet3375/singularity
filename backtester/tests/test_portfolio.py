"""Hand-calculated cash balances and rejection checks for executed fills."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from backtester.data_loader import load_prices
from backtester.portfolio import Fill, Portfolio


@pytest.mark.parametrize(
    "fee, after_buy, after_sell",
    [(D("0"), D("500"), D("1100")), (D("2"), D("498"), D("1096"))],
)
def test_round_trip(fee: D, after_buy: D, after_sell: D) -> None:
    portfolio = Portfolio(D("1000"))
    buy = Fill("F001", "AAA", "BUY", 5, D("100"), fee)
    sell = Fill("F002", "AAA", "SELL", 5, D("120"), fee)
    assert portfolio.cash == D("1000")
    assert portfolio.positions == {}
    assert portfolio.fills == ()

    portfolio.apply_fill(buy)
    assert portfolio.cash == after_buy
    assert portfolio.positions == {"AAA": 5}
    assert portfolio.fills == (buy,)

    portfolio.apply_fill(sell)
    assert portfolio.cash == after_sell
    assert portfolio.positions == {}
    assert portfolio.fills == (buy, sell)

    # Even after closing the position, the original execution cannot be replayed.
    with pytest.raises(ValueError, match="duplicate fill ID"):
        portfolio.apply_fill(buy)
    assert portfolio.cash == after_sell
    assert portfolio.positions == {}
    assert portfolio.fills == (buy, sell)


def test_decimal_input_keeps_sub_paise_precision() -> None:
    example = load_prices(Path(__file__).parent / "fixtures" / "single_ticker.csv")[0]
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("F001", "AAA", "BUY", 1, example.close, D("0.01")))
    assert portfolio.cash == D("89.866543210987654321098765432110")


def test_two_tickers_and_partial_sale_preserve_decimal_rupees() -> None:
    portfolio = Portfolio(D("1000"))
    with localcontext(prec=3):
        portfolio.apply_fill(Fill("F001", "AAA", "BUY", 3, D("10.125"), D("0.005")))
        assert portfolio.cash == D("969.620")
        portfolio.apply_fill(Fill("F002", "BBB", "BUY", 2, D("50.25"), D("0.12")))
        assert portfolio.cash == D("869.000")
        portfolio.apply_fill(Fill("F003", "AAA", "SELL", 1, D("12.60"), D("0.10")))
        assert portfolio.cash == D("881.50")
    assert portfolio.positions == {"AAA": 2, "BBB": 2}
    assert [fill.fill_id for fill in portfolio.fills] == ["F001", "F002", "F003"]


def test_fee_alone_makes_buy_unaffordable_and_rejection_does_not_use_id() -> None:
    portfolio = Portfolio(D("500"))
    attempted = Fill("F001", "AAA", "BUY", 5, D("100"), D("0.01"))
    with pytest.raises(ValueError, match="insufficient cash"):
        portfolio.apply_fill(attempted)
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("500"), {}, ())

    accepted = replace(attempted, fee=D("0"))
    portfolio.apply_fill(accepted)
    assert portfolio.cash == D("0")
    assert portfolio.positions == {"AAA": 5}
    assert portfolio.fills == (accepted,)


@pytest.mark.parametrize(
    "attempt, reason",
    [
        (Fill("F002", "AAA", "SELL", 3, D("5"), D("0")), "insufficient shares"),
        (Fill("F002", "BBB", "SELL", 1, D("5"), D("0")), "insufficient shares"),
        (Fill("F002", "AAA", "BUY", 1, D("1"), D("0")), "insufficient cash"),
        (Fill("F002", "AAA", "SELL", 1, D("1"), D("1.01")), "insufficient cash"),
        (Fill("F001", "AAA", "BUY", 2, D("5"), D("0")), "duplicate fill ID"),
        (Fill("F001", "AAA", "SELL", 1, D("7"), D("0")), "duplicate fill ID"),
        (Fill("F001", "BBB", "BUY", 1, D("1"), D("0")), "duplicate fill ID"),
    ],
)
def test_rejection_preserves_cash_positions_and_fill_log(attempt: Fill, reason: str) -> None:
    portfolio = Portfolio(D("10"))
    first = Fill("F001", "AAA", "BUY", 2, D("5"), D("0"))
    portfolio.apply_fill(first)
    with pytest.raises(ValueError, match=reason):
        portfolio.apply_fill(attempt)
    assert portfolio.cash == D("0")
    assert portfolio.positions == {"AAA": 2}
    assert portfolio.fills == (first,)


def test_same_terms_with_distinct_ids_are_two_executions() -> None:
    portfolio = Portfolio(D("100"))
    first = Fill("F001", "AAA", "BUY", 1, D("20"), D("1"))
    second = replace(first, fill_id="F002")
    portfolio.apply_fill(first)
    portfolio.apply_fill(second)
    assert portfolio.cash == D("58")
    assert portfolio.positions == {"AAA": 2}
    assert portfolio.fills == (first, second)


def test_fill_and_saved_positions_are_read_only() -> None:
    portfolio = Portfolio(D("30"))
    buy = Fill("F001", "AAA", "BUY", 1, D("10"), D("0"))
    portfolio.apply_fill(buy)
    saved = portfolio.positions
    with pytest.raises(FrozenInstanceError):
        buy.quantity = 2
    with pytest.raises(TypeError):
        saved["AAA"] = 2
    portfolio.apply_fill(replace(buy, fill_id="F002"))
    assert saved == {"AAA": 1}
    assert portfolio.positions == {"AAA": 2}


@pytest.mark.parametrize(
    "field, value",
    [
        ("fill_id", ""),
        ("fill_id", " F001"),
        ("ticker", "  "),
        ("side", "HOLD"),
        ("quantity", 0),
        ("quantity", -1),
        ("quantity", True),
        ("quantity", D("1.5")),
        ("price", D("0")),
        ("price", D("-0.01")),
        ("price", D("NaN")),
        ("price", D("Infinity")),
        ("price", 10000),
        ("price", 10.5),
        ("fee", D("-0.01")),
        ("fee", D("NaN")),
        ("fee", D("Infinity")),
        ("fee", True),
        ("fee", 0.1),
    ],
)
def test_invalid_execution_fields(field: str, value: object) -> None:
    valid = Fill("F001", "AAA", "BUY", 1, D("10"), D("0"))
    with pytest.raises(ValueError, match=field):
        replace(valid, **{field: value})


@pytest.mark.parametrize("cash", [D("-1"), D("NaN"), D("Infinity"), 1000, 0.1])
def test_invalid_initial_cash(cash: object) -> None:
    with pytest.raises(ValueError, match="starting_cash"):
        Portfolio(cash)


def test_order_or_signal_cannot_affect_balances() -> None:
    portfolio = Portfolio(D("1000"))
    with pytest.raises(TypeError, match="executed Fill"):
        portfolio.apply_fill({"ticker": "AAA", "side": "BUY"})
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("1000"), {}, ())


def test_inexact_fee_is_rejected_instead_of_silently_lost() -> None:
    portfolio = Portfolio(D("10"))
    tiny_fee = Fill("F001", "AAA", "BUY", 1, D("1"), D("1e-65"))
    with pytest.raises(ValueError, match="precision"):
        portfolio.apply_fill(tiny_fee)
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("10"), {}, ())
