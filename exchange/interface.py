"""Public Python interface for the Singularity simulated stock exchange.

Architecture notes:
- Single stock only.
- All prices and cash amounts are integers in paise (1 INR = 100 paise).
- All quantities are whole shares (positive integers).
- Bots interact directly with this class in Python; no HTTP/web server is used.
- All return values are frozen read-only copies, never mutable internal state.
- Operations are serialized with a single lock; fill callbacks execute outside
  the lock after the entire order is processed.
"""

from collections import deque
import logging
import threading
from typing import Callable, Optional

from exchange.accounts import (
    release_for_order, release_shares, reserve_cash, reserve_for_order, reserve_shares,
)
from exchange.errors import (
    ExchangeError,
    InvalidOrderError,
    UnknownOrderError,
    UnknownTraderError,
)
from exchange.matching import MatchingEngine
from exchange.models import Account, Fill, Order, OrderStatus, Side, Trade
from exchange.order_book import BookDepth, OrderBook

FillCallback = Callable[[Fill], None]

_logger = logging.getLogger(__name__)


class Exchange:
    """Single-stock simulated exchange coordinating accounts, book, and matching."""

    def __init__(self, symbol: str = "SING") -> None:
        """Initialize an exchange instance for a single simulated stock.

        Args:
            symbol: Ticker identifier for the single stock traded on this exchange.
        """
        if not isinstance(symbol, str) or not symbol.strip():
            raise InvalidOrderError("symbol must be a non-empty string")
        self.symbol = symbol
        self._lock = threading.Lock()
        self._sequence = 0
        self._order_counter = 0
        self._book = OrderBook()
        self._engine = MatchingEngine(self._book, sequence_fn=self._next_sequence)
        self._accounts: dict[str, Account] = {}
        self._filled_orders: dict[str, Order] = {}
        self._client_orders: dict[tuple[str, str], tuple[tuple[Side, int, int], str]] = {}
        self._trades: list[Trade] = []
        self._fill_callbacks: dict[str, list[FillCallback]] = {}
        self._unread_fills: dict[str, deque[Fill]] = {}

    def _next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def _require_trader(self, trader_id: str) -> Account:
        if not isinstance(trader_id, str) or trader_id not in self._accounts:
            raise UnknownTraderError(f"Unknown trader_id: {trader_id!r}")
        return self._accounts[trader_id]

    def _get_order_unlocked(self, order_id: str) -> Order:
        if self._book.has_order(order_id):
            return self._book.get_order(order_id)
        if isinstance(order_id, str) and order_id in self._filled_orders:
            return self._filled_orders[order_id]
        raise UnknownOrderError(f"Unknown order_id: {order_id!r}")

    def register_trader(
        self,
        trader_id: str,
        initial_cash_paise: int,
        initial_shares: int = 0,
    ) -> Account:
        """Register a trader account with starting virtual cash and shares.

        Args:
            trader_id: Unique non-empty identifier for the trader or bot.
            initial_cash_paise: Starting cash balance in integer paise (>= 0).
            initial_shares: Starting whole-share inventory (>= 0).

        Returns:
            A frozen ``Account`` snapshot of the newly created trader account.

        Raises:
            InvalidOrderError: If ``trader_id`` is invalid/already registered or
                initial balances are non-integer.
            InsufficientCashError: If ``initial_cash_paise`` is negative.
            InsufficientSharesError: If ``initial_shares`` is negative.
        """
        with self._lock:
            if not isinstance(trader_id, str) or not trader_id.strip():
                raise InvalidOrderError("trader_id must be a non-empty string")
            if trader_id in self._accounts:
                raise InvalidOrderError(f"Duplicate trader_id: {trader_id!r}")

            account = Account(
                trader_id=trader_id,
                cash_paise=initial_cash_paise,
                reserved_cash_paise=0,
                shares=initial_shares,
                reserved_shares=0,
            )
            self._accounts[trader_id] = account
            self._fill_callbacks[trader_id] = []
            self._unread_fills[trader_id] = deque()
            return account

    def submit_limit_order(
        self,
        trader_id: str,
        side: Side,
        price_paise: int,
        quantity: int,
        client_order_id: str,
    ) -> Order:
        """Submit a limit order for the exchange's single stock.

        Idempotent per ``(trader_id, client_order_id)``: retrying with the same
        client order ID and identical parameters returns the existing ``Order``
        snapshot without creating a duplicate order. Reusing the same
        ``client_order_id`` with different parameters raises ``InvalidOrderError``.
        """
        return self._submit(trader_id, side, price_paise, quantity, client_order_id, market=False)

    def submit_market_order(
        self, trader_id: str, side: Side, quantity: int, client_order_id: str
    ) -> Order:
        """Fill immediately against available liquidity and expire any remainder."""
        return self._submit(trader_id, side, 0, quantity, client_order_id, market=True)

    def _submit(
        self, trader_id: str, side: Side, price_paise: int, quantity: int,
        client_order_id: str, *, market: bool,
    ) -> Order:
        pending_notifications: list[tuple[FillCallback, Fill]] = []

        with self._lock:
            prev_account = self._require_trader(trader_id)
            if not isinstance(side, Side):
                raise InvalidOrderError(
                    f"side must be a Side enum member (got {side!r})"
                )
            if (
                not isinstance(price_paise, int)
                or isinstance(price_paise, bool)
                or (not market and price_paise <= 0)
            ):
                raise InvalidOrderError(
                    f"price_paise must be a positive integer (got {price_paise!r})"
                )
            if (
                not isinstance(quantity, int)
                or isinstance(quantity, bool)
                or quantity <= 0
            ):
                raise InvalidOrderError(
                    f"quantity must be a positive integer (got {quantity!r})"
                )
            if not isinstance(client_order_id, str) or not client_order_id.strip():
                raise InvalidOrderError("client_order_id must be a non-empty string")

            idem_key = (trader_id, client_order_id)
            spec = (side, price_paise, quantity)
            if idem_key in self._client_orders:
                orig_spec, orig_order_id = self._client_orders[idem_key]
                if orig_spec != spec:
                    raise InvalidOrderError(
                        f"client_order_id {client_order_id!r} already used by "
                        f"{trader_id!r} with different parameters"
                    )
                return self._get_order_unlocked(orig_order_id)

            if market and side is Side.BUY:
                cost = self._engine.market_buy_cost(quantity)
                reserved_account = reserve_cash(prev_account, cost) if cost else prev_account
            elif market:
                reserved_account = reserve_shares(prev_account, quantity)
            else:
                reserved_account = reserve_for_order(prev_account, side, price_paise, quantity)

            prev_seq = self._sequence
            prev_order_counter = self._order_counter
            self._order_counter += 1
            order_id = f"ord-{self._order_counter}"
            seq = self._next_sequence()

            incoming = Order(
                order_id=order_id,
                client_order_id=client_order_id,
                trader_id=trader_id,
                side=side,
                price_paise=price_paise,
                quantity=quantity,
                remaining_quantity=quantity,
                status=OrderStatus.OPEN,
                sequence=seq,
                is_market=market,
            )

            self._accounts[trader_id] = reserved_account
            try:
                result = self._engine.match(incoming, self._accounts)
            except ExchangeError:
                self._accounts[trader_id] = prev_account
                self._sequence = prev_seq
                self._order_counter = prev_order_counter
                raise

            if market and side is Side.SELL and result.order.remaining_quantity:
                self._accounts[trader_id] = release_shares(
                    self._accounts[trader_id], result.order.remaining_quantity
                )
            self._client_orders[idem_key] = (spec, result.order.order_id)
            if not self._book.has_order(result.order.order_id):
                self._filled_orders[result.order.order_id] = result.order
            if result.trades:
                self._trades.extend(result.trades)
                pending_notifications = self._build_fill_notifications(
                    incoming, result.trades
                )

            final_order = result.order

        for callback, fill_event in pending_notifications:
            try:
                callback(fill_event)
            except Exception:
                _logger.exception(
                    "Fill callback failed for trader %s on trade %s",
                    fill_event.trader_id,
                    fill_event.trade_id,
                )

        return final_order

    def _build_fill_notifications(
        self, incoming: Order, trades: tuple[Trade, ...]
    ) -> list[tuple[FillCallback, Fill]]:
        notifications: list[tuple[FillCallback, Fill]] = []
        taker_remaining = incoming.quantity

        for trade in trades:
            taker_remaining -= trade.quantity
            maker_order_id = (
                trade.sell_order_id
                if incoming.side is Side.BUY
                else trade.buy_order_id
            )
            maker_order = self._book.get_order(maker_order_id)

            taker_fill = Fill(
                trade_id=trade.trade_id,
                order_id=incoming.order_id,
                client_order_id=incoming.client_order_id,
                trader_id=incoming.trader_id,
                side=incoming.side,
                price_paise=trade.price_paise,
                quantity=trade.quantity,
                remaining_quantity=taker_remaining,
                sequence=trade.sequence,
                role="TAKER",
            )
            maker_fill = Fill(
                trade_id=trade.trade_id,
                order_id=maker_order.order_id,
                client_order_id=maker_order.client_order_id,
                trader_id=maker_order.trader_id,
                side=maker_order.side,
                price_paise=trade.price_paise,
                quantity=trade.quantity,
                remaining_quantity=maker_order.remaining_quantity,
                sequence=trade.sequence,
                role="MAKER",
            )

            for fill_event in (maker_fill, taker_fill):
                self._unread_fills[fill_event.trader_id].append(fill_event)
                for cb in self._fill_callbacks[fill_event.trader_id]:
                    notifications.append((cb, fill_event))

        return notifications

    def cancel_order(self, trader_id: str, order_id: str) -> Order:
        """Cancel an open or partially filled order and release reserved funds/shares."""
        with self._lock:
            acct = self._require_trader(trader_id)
            order = self._get_order_unlocked(order_id)
            if order.trader_id != trader_id:
                raise InvalidOrderError(
                    f"Trader {trader_id!r} does not own order {order_id!r}"
                )
            if not self._book.has_order(order_id):
                raise InvalidOrderError(
                    f"Cannot cancel order {order_id!r} with status {order.status}"
                )
            cancelled = self._book.cancel_order(order_id)
            self._accounts[trader_id] = release_for_order(acct, cancelled)
            return cancelled

    def get_order(self, order_id: str) -> Order:
        """Fetch a frozen snapshot of a single order by exchange order ID."""
        with self._lock:
            return self._get_order_unlocked(order_id)

    def get_open_orders(self, trader_id: str) -> tuple[Order, ...]:
        """List all currently open or partially filled orders for a trader."""
        with self._lock:
            self._require_trader(trader_id)
            orders = [
                order
                for order in self._book.all_open_orders()
                if order.trader_id == trader_id
            ]
            orders.sort(key=lambda o: o.sequence)
            return tuple(orders)

    def get_best_bid_ask(self) -> tuple[Optional[int], Optional[int]]:
        """Return the current top-of-book prices in paise."""
        with self._lock:
            return self._book.best_bid_ask()

    def get_depth(self, levels: int = 5) -> BookDepth:
        """Return aggregated order book depth up to ``levels`` price levels per side."""
        with self._lock:
            return self._book.get_depth(levels=levels)

    def get_account(self, trader_id: str) -> Account:
        """Fetch a trader's current balances and reserved holdings."""
        with self._lock:
            return self._require_trader(trader_id)

    def get_trades(self, limit: Optional[int] = None) -> tuple[Trade, ...]:
        """Fetch executed trades in chronological order (or most recent ``limit``)."""
        with self._lock:
            if limit is None:
                return tuple(self._trades)
            if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
                raise InvalidOrderError(
                    f"limit must be a positive integer (got {limit!r})"
                )
            return tuple(self._trades[-limit:])

    def subscribe_fills(self, trader_id: str, callback: FillCallback) -> None:
        """Register a callback to receive push notifications when orders fill."""
        with self._lock:
            self._require_trader(trader_id)
            if not callable(callback):
                raise InvalidOrderError("callback must be callable")
            self._fill_callbacks[trader_id].append(callback)

    def poll_fills(self, trader_id: str) -> tuple[Fill, ...]:
        """Retrieve and clear unread fill notifications for a trader."""
        with self._lock:
            self._require_trader(trader_id)
            dq = self._unread_fills[trader_id]
            events = tuple(dq)
            dq.clear()
            return events
