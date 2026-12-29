"""Limit order book with price-time priority for a single stock.

Design:
- Price-time priority: highest bid price and lowest ask price first; within the
  same price level, earlier orders (FIFO) have priority.
- Uses ``heapq`` for best-price discovery (negated prices for max-heap bids,
  positive prices for min-heap asks), ``collections.deque`` per price level for
  FIFO time priority, and a ``dict`` for O(1) order lookup by ID.
- Cancellations are lazy: they update the frozen order snapshot and price-level
  totals without searching or rebuilding heaps or deques. Dead entries are
  skipped and cleaned when inspecting top-of-book.
- No matching, account balances, or settlement logic lives here.
"""

from collections import deque
from dataclasses import replace
import heapq
from typing import Iterator, NamedTuple, Optional

from exchange.errors import InvalidOrderError, UnknownOrderError
from exchange.models import Order, OrderStatus, Side

_ACTIVE_STATUSES = frozenset({OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED})


class BookDepth(NamedTuple):
    """Read-only snapshot of aggregated resting volume per price level."""

    bids: tuple[tuple[int, int], ...]
    asks: tuple[tuple[int, int], ...]


class OrderBook:
    """Single-stock limit order book supporting O(1) lookup and lazy cancellation."""

    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}
        self._bid_heap: list[int] = []
        self._ask_heap: list[int] = []
        self._in_bid_heap: set[int] = set()
        self._in_ask_heap: set[int] = set()
        self._bid_levels: dict[int, deque[str]] = {}
        self._ask_levels: dict[int, deque[str]] = {}
        self._bid_level_qty: dict[int, int] = {}
        self._ask_level_qty: dict[int, int] = {}

    def add_order(self, order: Order) -> Order:
        """Add an open (or partially filled) order to its side and price queue."""
        if not isinstance(order, Order):
            raise InvalidOrderError(f"Expected Order instance (got {order!r})")
        if order.is_market:
            raise InvalidOrderError("Market orders cannot rest")
        if order.order_id in self._orders:
            raise InvalidOrderError(f"Duplicate order_id: {order.order_id!r}")
        if order.status not in _ACTIVE_STATUSES:
            raise InvalidOrderError(
                f"Cannot add non-open order {order.order_id!r} with status {order.status}"
            )

        self._orders[order.order_id] = order

        levels, level_qty, heap, in_heap, sign = self._side_structures(order.side)
        price = order.price_paise
        if price not in levels:
            levels[price] = deque()
        levels[price].append(order.order_id)
        level_qty[price] = level_qty.get(price, 0) + order.remaining_quantity

        if price not in in_heap:
            heapq.heappush(heap, sign * price)
            in_heap.add(price)

        return order

    def cancel_order(self, order_id: str) -> Order:
        """Mark an active order as cancelled lazily without touching the heap."""
        order = self.get_order(order_id)
        if order.status not in _ACTIVE_STATUSES:
            raise InvalidOrderError(
                f"Cannot cancel order {order_id!r} with status {order.status}"
            )

        cancelled = replace(order, status=OrderStatus.CANCELLED)
        self._orders[order_id] = cancelled
        self._decrement_level_qty(order.side, order.price_paise, order.remaining_quantity)
        return cancelled

    def reduce_order(self, order_id: str, fill_quantity: int) -> Order:
        """Reduce an active order's remaining quantity and remove it if filled."""
        if (
            not isinstance(fill_quantity, int)
            or isinstance(fill_quantity, bool)
            or fill_quantity <= 0
        ):
            raise InvalidOrderError(
                f"fill_quantity must be a positive integer (got {fill_quantity!r})"
            )

        order = self.get_order(order_id)
        if order.status not in _ACTIVE_STATUSES:
            raise InvalidOrderError(
                f"Cannot reduce order {order_id!r} with status {order.status}"
            )
        if fill_quantity > order.remaining_quantity:
            raise InvalidOrderError(
                f"fill_quantity ({fill_quantity}) exceeds remaining_quantity "
                f"({order.remaining_quantity}) for order {order_id!r}"
            )

        new_remaining = order.remaining_quantity - fill_quantity
        new_status = (
            OrderStatus.FILLED if new_remaining == 0 else OrderStatus.PARTIALLY_FILLED
        )
        updated = replace(
            order,
            remaining_quantity=new_remaining,
            status=new_status,
        )
        self._orders[order_id] = updated
        self._decrement_level_qty(order.side, order.price_paise, fill_quantity)

        if new_remaining == 0:
            self._clean_level_front(order.side, order.price_paise)

        return updated

    def has_order(self, order_id: str) -> bool:
        """Return True if ``order_id`` has ever been added to this book."""
        return isinstance(order_id, str) and order_id in self._orders

    def get_order(self, order_id: str) -> Order:
        """Return the latest frozen Order snapshot for ``order_id``."""
        if not isinstance(order_id, str) or order_id not in self._orders:
            raise UnknownOrderError(f"Unknown order_id: {order_id!r}")
        return self._orders[order_id]

    def iter_priority_orders(self, side: Side) -> Iterator[Order]:
        """Yield active orders on ``side`` in price-time priority without mutating."""
        if not isinstance(side, Side):
            raise InvalidOrderError(f"side must be a Side enum member (got {side!r})")

        levels = self._bid_levels if side is Side.BUY else self._ask_levels
        level_qty = self._bid_level_qty if side is Side.BUY else self._ask_level_qty
        prices = sorted(level_qty.keys(), reverse=(side is Side.BUY))

        for price in prices:
            for order_id in levels.get(price, ()):
                order = self._orders[order_id]
                if order.status in _ACTIVE_STATUSES:
                    yield order

    def all_open_orders(self) -> tuple[Order, ...]:
        """Return all currently active (OPEN or PARTIALLY_FILLED) orders."""
        return tuple(
            order
            for order in self._orders.values()
            if order.status in _ACTIVE_STATUSES
        )

    def best_bid(self) -> Optional[int]:
        """Return the highest active bid price in paise, or None if no bids."""
        top = self.peek_best(Side.BUY)
        return None if top is None else top.price_paise

    def best_ask(self) -> Optional[int]:
        """Return the lowest active ask price in paise, or None if no asks."""
        top = self.peek_best(Side.SELL)
        return None if top is None else top.price_paise

    def best_bid_ask(self) -> tuple[Optional[int], Optional[int]]:
        """Return ``(best_bid_paise, best_ask_paise)``."""
        return (self.best_bid(), self.best_ask())

    def peek_best(self, side: Side) -> Optional[Order]:
        """Return the highest-priority active order on ``side``, or None if empty."""
        if not isinstance(side, Side):
            raise InvalidOrderError(f"side must be a Side enum member (got {side!r})")

        levels, level_qty, heap, in_heap, _ = self._side_structures(side)
        sign = -1 if side is Side.BUY else 1

        while heap:
            price = sign * heap[0]
            self._clean_level_front(side, price)
            dq = levels.get(price)
            if dq:
                return self._orders[dq[0]]

            heapq.heappop(heap)
            in_heap.discard(price)
            levels.pop(price, None)
            level_qty.pop(price, None)

        return None

    def get_depth(self, levels: int = 5) -> BookDepth:
        """Return up to ``levels`` active price levels per side, best price first."""
        if not isinstance(levels, int) or isinstance(levels, bool) or levels <= 0:
            raise InvalidOrderError(f"levels must be a positive integer (got {levels!r})")

        top_bids = tuple(
            heapq.nlargest(levels, self._bid_level_qty.items(), key=lambda item: item[0])
        )
        top_asks = tuple(
            heapq.nsmallest(levels, self._ask_level_qty.items(), key=lambda item: item[0])
        )
        return BookDepth(bids=top_bids, asks=top_asks)

    def _side_structures(
        self, side: Side
    ) -> tuple[dict[int, deque[str]], dict[int, int], list[int], set[int], int]:
        if side is Side.BUY:
            return (
                self._bid_levels,
                self._bid_level_qty,
                self._bid_heap,
                self._in_bid_heap,
                -1,
            )
        return (
            self._ask_levels,
            self._ask_level_qty,
            self._ask_heap,
            self._in_ask_heap,
            1,
        )

    def _decrement_level_qty(self, side: Side, price_paise: int, delta: int) -> None:
        level_qty = self._bid_level_qty if side is Side.BUY else self._ask_level_qty
        remaining = level_qty.get(price_paise, 0) - delta
        if remaining <= 0:
            level_qty.pop(price_paise, None)
        else:
            level_qty[price_paise] = remaining

    def _clean_level_front(self, side: Side, price_paise: int) -> None:
        levels = self._bid_levels if side is Side.BUY else self._ask_levels
        dq = levels.get(price_paise)
        if dq is None:
            return
        while dq and self._orders[dq[0]].status not in _ACTIVE_STATUSES:
            dq.popleft()
        if not dq:
            levels.pop(price_paise, None)
