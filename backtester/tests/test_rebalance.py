"""Close sizing and next-open settlement against hand-calculated examples."""

from datetime import date
from decimal import Decimal as D, localcontext

import pytest

from backtester.data_loader import PriceBar
from backtester.execution import Rejection
from backtester.history import decision_contexts
from backtester.portfolio import Fill, Portfolio
from backtester.rebalance import execute_rebalance, plan_rebalance
from backtester.valuation import MissingValuationError


FRIDAY = date(2024, 3, 1)
MONDAY = date(2024, 3, 4)


def bar(ticker, price, day=FRIDAY):
    price = D(price)
    return PriceBar(day, ticker, price, price, price, price, D("100"))


CLOSE = next(decision_contexts([bar("A", "100"), bar("B", "50")], lookback=1))


def settle(portfolio, orders, opens, *, slip=0, fee=0):
    return execute_rebalance(
        portfolio, orders, previous_session=FRIDAY, session=MONDAY,
        opens=opens, slippage_bps=slip, fee_bps=fee,
    )


def test_equal_weights_are_fixed_at_close_even_if_open_falls():
    portfolio = Portfolio(D("1000"))
    orders = plan_rebalance(portfolio, CLOSE, {"B": 0.5, "A": D("0.5")})
    assert [(o.ticker, o.side, o.quantity) for o in orders] == [
        ("A", "BUY", 5), ("B", "BUY", 10),
    ]
    assert orders == plan_rebalance(portfolio, CLOSE, {"A": 0.5, "B": 0.5})
    assert all(o.decision_date == FRIDAY for o in orders)
    assert len({o.order_id for o in orders}) == 2
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("1000"), {}, ())

    results = settle(portfolio, orders, {"B": D("50"), "A": D("90")})
    assert tuple(r.outcome for r in results) == portfolio.fills
    assert portfolio.positions == {"A": 5, "B": 10}
    assert portfolio.cash == D("50")


def test_marked_equity_and_existing_shares_determine_deltas():
    portfolio = Portfolio(D("900"))
    portfolio.apply_fill(Fill("seed", "A", "BUY", 5, D("80"), D("0")))
    # Cash 500 + A marked at 500 = 1000. Target A=3, B=6, leaving 40% cash.
    with localcontext(prec=2):
        orders = plan_rebalance(portfolio, CLOSE, {"B": 0.3, "A": 0.3})
    assert [(o.ticker, o.side, o.quantity) for o in orders] == [
        ("A", "SELL", 2), ("B", "BUY", 6),
    ]
    settle(portfolio, orders, {"A": D("100"), "B": D("50")})
    assert (portfolio.positions, portfolio.cash) == ({"A": 3, "B": 6}, D("400"))


def test_floor_quantities_and_no_churn_when_already_at_target():
    portfolio = Portfolio(D("999.99"))
    portfolio.apply_fill(Fill("seed", "A", "BUY", 4, D("100"), D("0")))
    # Each allocation is 499.995. Four A already held, nine B affordable.
    orders = plan_rebalance(portfolio, CLOSE, {"A": 0.5, "B": 0.5})
    assert [(o.ticker, o.quantity) for o in orders] == [("B", 9)]
    assert plan_rebalance(portfolio, CLOSE, {"A": 0.5}) == ()


@pytest.mark.parametrize("weights", [{}, {"A": 0}, {"B": D("0")}])
def test_no_decision_holds_but_explicit_cash_liquidates(weights):
    portfolio = Portfolio(D("200"))
    portfolio.apply_fill(Fill("seed", "A", "BUY", 2, D("100"), D("0")))
    assert plan_rebalance(portfolio, CLOSE, None) == ()
    orders = plan_rebalance(portfolio, CLOSE, weights)
    assert [(o.ticker, o.side, o.quantity) for o in orders] == [("A", "SELL", 2)]
    settle(portfolio, orders, {"A": D("110")}, slip=100, fee=100)
    # 2 x 108.90 less 2.178 fee.
    assert portfolio.positions == {}
    assert portfolio.cash == D("215.622")


def test_omitted_holdings_sell_in_order_before_buys_and_fund_them():
    portfolio = Portfolio(D("200"))
    for ticker in ("Z", "Y"):
        portfolio.apply_fill(Fill(ticker, ticker, "BUY", 1, D("100"), D("0")))
    bars = [bar(t, "100") for t in ("A", "B", "Y", "Z")]
    context = next(decision_contexts(bars, lookback=1))
    orders = plan_rebalance(portfolio, context, {"B": 0.5, "A": 0.5})
    assert [o.ticker for o in orders] == ["Y", "Z", "A", "B"]
    opens = {"Z": D("100"), "B": D("100"), "A": D("100"), "Y": D("100")}
    results = settle(portfolio, reversed(orders), opens, fee=100)
    assert [r.order.ticker for r in results] == ["Y", "Z", "A", "B"]
    # Sales net 198. A costs 101. B cannot use the gross sale proceeds.
    assert portfolio.positions == {"A": 1}
    assert portfolio.cash == D("97")
    assert results[-1].outcome == Rejection("insufficient cash including fee")


@pytest.mark.parametrize(
    "opening, slip, fee",
    [("101", 0, 0), ("100", 1, 0), ("100", 0, 1)],
)
def test_gap_slippage_or_fee_rejects_unaffordable_buy_in_full(opening, slip, fee):
    portfolio = Portfolio(D("1000"))
    orders = plan_rebalance(portfolio, CLOSE, {"A": 1})
    assert orders[0].quantity == 10
    result, = settle(portfolio, orders, {"A": D(opening)}, slip=slip, fee=fee)
    assert result.outcome == Rejection("insufficient cash including fee")
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("1000"), {}, ())


def test_exact_cash_including_slippage_and_fee_is_accepted():
    # 10 x 100.10 + 0.25% of 1001 = 1003.5025 exactly.
    portfolio = Portfolio(D("1003.5025"))
    orders = plan_rebalance(portfolio, CLOSE, {"A": 1})
    result, = settle(portfolio, orders, {"A": D("100")}, slip=10, fee=25)
    assert result.outcome == Fill(orders[0].order_id, "A", "BUY", 10, D("100.10"), D("2.5025"))
    assert (portfolio.cash, portfolio.positions) == (D("0"), {"A": 10})


def test_rejected_first_buy_does_not_block_later_affordable_buy():
    portfolio = Portfolio(D("1000"))
    orders = plan_rebalance(portfolio, CLOSE, {"A": 0.5, "B": 0.5})
    first, second = settle(portfolio, orders, {"A": D("210"), "B": D("50")}, slip=10, fee=25)
    assert first.outcome == Rejection("insufficient cash including fee")
    assert second.outcome == Fill(orders[1].order_id, "B", "BUY", 10, D("50.05"), D("1.25125"))
    assert portfolio.cash == D("498.24875")
    assert portfolio.positions == {"B": 10}


def test_missing_sale_open_never_funds_a_buy():
    portfolio = Portfolio(D("100"))
    portfolio.apply_fill(Fill("seed", "B", "BUY", 2, D("50"), D("0")))
    orders = plan_rebalance(portfolio, CLOSE, {"A": 1})
    sale, buy = settle(portfolio, orders, {"A": D("100")})
    assert sale.outcome == Rejection("missing opening bar for B on 2024-03-04")
    assert buy.outcome == Rejection("insufficient cash including fee")
    assert (portfolio.cash, portfolio.positions) == (D("0"), {"B": 2})


def test_late_open_and_replay_cannot_duplicate_a_fill():
    portfolio = Portfolio(D("1000"))
    orders = plan_rebalance(portfolio, CLOSE, {"A": 0.5})
    opens = {"A": D("100")}
    late, = execute_rebalance(
        portfolio, orders, previous_session=MONDAY, session=date(2024, 3, 5),
        opens=opens, slippage_bps=0, fee_bps=0,
    )
    assert late.outcome == Rejection("opening is not the next market session")
    assert portfolio.fills == ()
    settle(portfolio, orders, opens)
    replay, = settle(portfolio, orders, opens)
    assert isinstance(replay.outcome, Rejection)
    assert "duplicate fill ID" in replay.outcome.reason
    assert portfolio.cash == D("500")
    assert len(portfolio.fills) == 1


@pytest.mark.parametrize(
    "weights",
    [
        {"UNKNOWN": 0}, {"UNKNOWN": 1}, {"A": D("-0.01")}, {"A": D("NaN")},
        {"A": D("sNaN")}, {"A": float("inf")}, {"A": float("-inf")},
        {"A": True}, {"A": "0.5"}, {"A": 1.01}, {"A": 0.6, "B": 0.5},
        {"A": 1, "B": D("1e-60")},
    ],
)
def test_invalid_weights_cannot_change_existing_holdings(weights):
    portfolio = Portfolio(D("100"))
    seed = Fill("seed", "A", "BUY", 1, D("100"), D("0"))
    portfolio.apply_fill(seed)
    with pytest.raises(ValueError):
        plan_rebalance(portfolio, CLOSE, weights)
    assert (portfolio.cash, portfolio.positions, portfolio.fills) == (D("0"), {"A": 1}, (seed,))


def test_sizing_needs_close_phase_and_fresh_prices():
    portfolio = Portfolio(D("100"))
    bars = [bar("A", "100"), bar("B", "50", MONDAY)]
    opening = next(decision_contexts(bars, lookback=1, phase="open"))
    with pytest.raises(ValueError, match="close"):
        plan_rebalance(portfolio, opening, {})
    friday, monday = decision_contexts(bars, lookback=1)
    with pytest.raises(ValueError, match="unknown symbol"):
        plan_rebalance(portfolio, friday, {"B": 1})
    with pytest.raises(ValueError, match="missing decision close"):
        plan_rebalance(portfolio, monday, {"A": 1})
    portfolio.apply_fill(Fill("seed", "A", "BUY", 1, D("100"), D("0")))
    with pytest.raises(MissingValuationError):
        plan_rebalance(portfolio, monday, {"B": 1})
