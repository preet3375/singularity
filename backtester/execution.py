"""Local close-to-next-open execution in Decimal rupees, without settlement."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from typing import Literal

from .portfolio import Fill, _MONEY, _validate_money


@dataclass(frozen=True, slots=True)
class CloseOrder:
    """One whole-share order decided at the close, with a stable execution ID."""

    order_id: str
    decision_date: date
    ticker: str
    side: Literal["BUY", "SELL"]
    quantity: int


@dataclass(frozen=True, slots=True)
class OpeningEvent:
    """Adjacent market sessions, even when the ticker has no opening price."""

    previous_session: date
    session: date
    ticker: str
    open_price: Decimal | None


@dataclass(frozen=True, slots=True)
class Rejection:
    reason: str


def _rate(name: str, bps: Decimal | int) -> Decimal:
    if type(bps) is int:
        bps = Decimal(bps)
    if not isinstance(bps, Decimal) or not bps.is_finite() or not 0 <= bps < 10_000:
        raise ValueError(f"{name} must be a finite Decimal or int in [0, 10000)")
    return bps / 10_000


def execute_at_open(
    order: CloseOrder,
    event: OpeningEvent | None,
    *,
    slippage_bps: Decimal | int,
    fee_bps: Decimal | int,
) -> Fill | Rejection:
    """Price one full order at the first market open after its decision.

    The caller supplies actual session boundaries, never the ticker's next
    available observation. A missing open expires the order. The caller
    retains the event date and decides whether to settle the returned fill.
    """
    if not isinstance(order, CloseOrder) or type(order.decision_date) is not date:
        return Rejection("expected a dated close order")
    if not isinstance(event, OpeningEvent):
        return Rejection("no eligible opening event")
    if type(event.session) is not date or type(event.previous_session) is not date:
        return Rejection("invalid market session dates")
    if event.session <= order.decision_date:
        return Rejection("opening must be after the decision date")
    if event.previous_session != order.decision_date:
        return Rejection("opening is not the next market session")
    if event.ticker != order.ticker:
        return Rejection("opening ticker does not match order")
    if event.open_price is None:
        return Rejection(f"missing opening bar for {order.ticker} on {event.session}")
    if order.side not in ("BUY", "SELL"):
        return Rejection("side must be BUY or SELL")
    if type(order.quantity) is not int or order.quantity <= 0:
        return Rejection("quantity must be a positive whole number of shares")

    try:
        _validate_money("open_price", event.open_price)
        if event.open_price == 0:
            return Rejection("open_price must be positive")
        with localcontext(_MONEY):
            slip = _rate("slippage_bps", slippage_bps)
            fee_rate = _rate("fee_bps", fee_bps)
            factor = 1 + slip if order.side == "BUY" else 1 - slip
            price = event.open_price * factor
            notional = price * order.quantity
            fee = notional * fee_rate
            return Fill(order.order_id, order.ticker, order.side, order.quantity, price, fee)
    except DecimalException:
        return Rejection("execution exceeds accounting precision")
    except ValueError as exc:
        return Rejection(str(exc))
