"""Price-time priority matching engine for the single-stock exchange.

Matches an incoming order (whose funds or shares are already reserved)
against resting orders in an OrderBook, settles buyer and seller accounts,
places any unfilled limit remainder onto the book, and returns the trades and final
order snapshot.
"""

from dataclasses import replace
from typing import Callable, MutableMapping, NamedTuple, Optional

from exchange.accounts import settle_trade
from exchange.errors import (
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    SelfTradeError,
    UnknownTraderError,
)
from exchange.models import Account, Order, OrderStatus, Side, Trade
from exchange.order_book import OrderBook


class MatchResult(NamedTuple):
    """Result of matching one incoming order: executed trades and final order."""

    trades: tuple[Trade, ...]
    order: Order


class MatchingEngine:
    """Matches incoming orders against an OrderBook and settles accounts."""

    def __init__(
        self,
        book: OrderBook,
        sequence_fn: Optional[Callable[[], int]] = None,
    ) -> None:
        self._book = book
        self._trade_counter = 0
        self._seq_counter = 0
        self._sequence_fn = sequence_fn if sequence_fn is not None else self._next_seq

    def _next_seq(self) -> int:
        self._seq_counter += 1
        return self._seq_counter

    def _next_trade_id(self) -> str:
        self._trade_counter += 1
        return f"trd-{self._trade_counter}"

    def match(
        self,
        order: Order,
        accounts: MutableMapping[str, Account],
    ) -> MatchResult:
        """Match ``order`` against ``self._book`` and settle ``accounts``.

        Preconditions (including reservation check and full self-trade scan) are
        validated before any book or account state is mutated.
        """
        self._validate_preconditions(order, accounts)

        return self._execute(order, accounts)

    def match_exercise(self, order: Order) -> MatchResult:
        """Match without account settlement for Guide 02 and Contract 2.

        Use a distinct internal participant per order. The caller handles
        connection ownership independently of these internal identifiers.
        """
        if order.status is not OrderStatus.OPEN or self._book.has_order(order.order_id):
            raise InvalidOrderError("Expected a new open order")
        return self._execute(order, None)

    def market_buy_cost(self, quantity: int) -> int:
        """Executable notional under the caller's exchange lock."""
        cost = 0
        for maker in self._book.iter_priority_orders(Side.SELL):
            size = min(quantity, maker.remaining_quantity)
            cost += size * maker.price_paise
            quantity -= size
            if not quantity:
                break
        return cost

    def _execute(self, order: Order, accounts: MutableMapping[str, Account] | None) -> MatchResult:
        opposite_side = Side.SELL if order.side is Side.BUY else Side.BUY
        remaining = order.remaining_quantity
        trades: list[Trade] = []

        while remaining > 0:
            resting = self._book.peek_best(opposite_side)
            if resting is None:
                break
            if not order.is_market and not self._prices_cross(order.side, order.price_paise, resting.price_paise):
                break

            fill_qty = min(remaining, resting.remaining_quantity)
            trade_price = resting.price_paise

            if order.side is Side.BUY:
                buyer_id, seller_id = order.trader_id, resting.trader_id
                buy_order_id, sell_order_id = order.order_id, resting.order_id
                buyer_limit = trade_price if order.is_market else order.price_paise
            else:
                buyer_id, seller_id = resting.trader_id, order.trader_id
                buy_order_id, sell_order_id = resting.order_id, order.order_id
                buyer_limit = resting.price_paise

            if accounts is not None:
                new_buyer, new_seller = settle_trade(
                    buyer=accounts[buyer_id],
                    seller=accounts[seller_id],
                    trade_price_paise=trade_price,
                    quantity=fill_qty,
                    buyer_limit_price_paise=buyer_limit,
                )
                accounts[buyer_id] = new_buyer
                accounts[seller_id] = new_seller

            self._book.reduce_order(resting.order_id, fill_qty)
            remaining -= fill_qty

            trades.append(
                Trade(
                    trade_id=self._next_trade_id(),
                    price_paise=trade_price,
                    quantity=fill_qty,
                    buyer_id=buyer_id,
                    seller_id=seller_id,
                    buy_order_id=buy_order_id,
                    sell_order_id=sell_order_id,
                    sequence=self._sequence_fn(),
                )
            )

        if remaining == 0:
            final_status = OrderStatus.FILLED
        elif order.is_market:
            final_status = OrderStatus.EXPIRED
        elif remaining < order.quantity:
            final_status = OrderStatus.PARTIALLY_FILLED
        else:
            final_status = OrderStatus.OPEN

        final_order = replace(
            order,
            remaining_quantity=remaining,
            status=final_status,
        )
        if remaining > 0 and not order.is_market:
            self._book.add_order(final_order)

        return MatchResult(trades=tuple(trades), order=final_order)

    def _validate_preconditions(
        self,
        order: Order,
        accounts: MutableMapping[str, Account],
    ) -> None:
        if not isinstance(order, Order):
            raise InvalidOrderError(f"Expected Order instance (got {order!r})")
        if order.status is not OrderStatus.OPEN or order.remaining_quantity != order.quantity:
            raise InvalidOrderError(
                f"Incoming order {order.order_id!r} must be OPEN with full remaining quantity"
            )
        if self._book.has_order(order.order_id):
            raise InvalidOrderError(f"Duplicate order_id: {order.order_id!r}")
        if order.trader_id not in accounts:
            raise UnknownTraderError(f"Unknown trader_id: {order.trader_id!r}")

        acct = accounts[order.trader_id]
        if order.side is Side.BUY:
            required_cash = (self.market_buy_cost(order.quantity) if order.is_market
                             else order.price_paise * order.quantity)
            if acct.reserved_cash_paise < required_cash:
                raise InsufficientCashError(
                    f"Buyer {order.trader_id!r} reserved {acct.reserved_cash_paise} paise, "
                    f"needs {required_cash} paise"
                )
        else:
            if acct.reserved_shares < order.quantity:
                raise InsufficientSharesError(
                    f"Seller {order.trader_id!r} reserved {acct.reserved_shares} shares, "
                    f"needs {order.quantity} shares"
                )

        # Dry-run scan across crossing resting orders to catch self-trades
        # and missing counterparties before mutating any state.
        opposite_side = Side.SELL if order.side is Side.BUY else Side.BUY
        remaining = order.remaining_quantity
        for resting in self._book.iter_priority_orders(opposite_side):
            if not order.is_market and not self._prices_cross(order.side, order.price_paise, resting.price_paise):
                break
            if resting.trader_id == order.trader_id:
                raise SelfTradeError(
                    f"Order {order.order_id!r} by {order.trader_id!r} would self-trade "
                    f"against resting order {resting.order_id!r}"
                )
            if resting.trader_id not in accounts:
                raise UnknownTraderError(f"Unknown trader_id: {resting.trader_id!r}")
            remaining -= min(remaining, resting.remaining_quantity)
            if remaining == 0:
                break

    @staticmethod
    def _prices_cross(incoming_side: Side, incoming_price: int, resting_price: int) -> bool:
        if incoming_side is Side.BUY:
            return incoming_price >= resting_price
        return incoming_price <= resting_price
