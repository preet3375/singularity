"""Size a complete target at the close and settle its orders at one market open."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext

from .execution import CloseOrder, OpeningEvent, Rejection, execute_at_open
from .history import DecisionContext
from .portfolio import Fill, Portfolio, _MONEY, _validate_money
from .valuation import value_portfolio


@dataclass(frozen=True, slots=True)
class OrderResult:
    order: CloseOrder
    outcome: Fill | Rejection


def _priority(order: CloseOrder) -> tuple[bool, str]:
    return order.side != "SELL", order.ticker


def _validated_weights(
    weights: Mapping[str, Decimal | int | float], context: DecisionContext
) -> dict[str, Decimal]:
    known = set(context.eligible_symbols)
    targets = {}
    total = Decimal(0)
    for ticker, weight in weights.items():
        if ticker not in known:
            raise ValueError(f"unknown symbol {ticker!r}")
        if type(weight) in (int, float):
            weight = Decimal(str(weight))
        if not isinstance(weight, Decimal) or not weight.is_finite() or weight < 0:
            raise ValueError(f"{ticker}: expected a finite nonnegative weight")
        total += weight
        if total > 1:
            raise ValueError("target weights sum above one")
        targets[ticker] = weight
    return targets


def _close_price(context: DecisionContext, ticker: str) -> Decimal:
    bars = context.history.trailing(ticker, 1)
    if not bars or bars[0].date != context.clock or bars[0].ticker != ticker:
        raise ValueError(f"{ticker}: missing decision close on {context.clock}")
    price = bars[0].close
    _validate_money("close", price)
    if price == 0:
        raise ValueError("close must be positive")
    return price


def plan_rebalance(
    portfolio: Portfolio,
    context: DecisionContext,
    weights: Mapping[str, Decimal | int | float] | None,
) -> tuple[CloseOrder, ...]:
    """Return close-sized deltas without changing holdings. None skips the decision.

    An empty mapping targets cash. One decision per close gives each ticker
    one stable order ID. Require current closes for valuation and positive targets.
    """
    if weights is None:
        return ()
    if not isinstance(weights, Mapping):
        raise TypeError("expected a mapping of target weights or None")
    if context.phase != "close":
        raise ValueError("sizing requires a close decision")

    holdings = portfolio.positions
    orders = []
    try:
        with localcontext(_MONEY):
            targets = _validated_weights(weights, context)
            equity = value_portfolio(portfolio, context).equity
            for ticker in sorted(holdings.keys() | targets.keys()):
                weight = targets.get(ticker, Decimal(0))
                shares = 0
                if weight:
                    shares = int((equity * weight) // _close_price(context, ticker))
                delta = shares - holdings.get(ticker, 0)
                if delta:
                    order_id = f"rebalance:{context.clock}:{ticker}"
                    side = "BUY" if delta > 0 else "SELL"
                    orders.append(CloseOrder(order_id, context.clock, ticker, side, abs(delta)))
    except DecimalException as exc:
        raise ValueError("target sizing exceeds accounting precision") from exc
    return tuple(sorted(orders, key=_priority))


def execute_rebalance(
    portfolio: Portfolio,
    orders: Iterable[CloseOrder],
    *,
    previous_session: date,
    session: date,
    opens: Mapping[str, Decimal],
    slippage_bps: Decimal | int,
    fee_bps: Decimal | int,
) -> tuple[OrderResult, ...]:
    """Settle sells before buys. Reject each unaffordable order in full.

    Only successful fills change the portfolio. Keep earlier settlements
    and continue after a rejection, using the actual remaining cash.
    """
    results = []
    for order in sorted(orders, key=_priority):
        event = OpeningEvent(previous_session, session, order.ticker, opens.get(order.ticker))
        outcome = execute_at_open(order, event, slippage_bps=slippage_bps, fee_bps=fee_bps)
        if isinstance(outcome, Fill):
            try:
                portfolio.apply_fill(outcome)
            except ValueError as exc:
                outcome = Rejection(str(exc))
        results.append(OrderResult(order, outcome))
    return tuple(results)
