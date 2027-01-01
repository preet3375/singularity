"""Bot-side client wrapper around the public Singularity Exchange interface."""

from dataclasses import dataclass
import threading
from typing import Optional
import uuid

from exchange import (
    Account,
    BookDepth,
    Exchange,
    ExchangeError,
    Fill,
    InvalidOrderError,
    Order,
    OrderStatus,
    Side,
    UnknownOrderError,
)

_ACTIVE_STATUSES = frozenset({OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED})
_CLOSED_STATUSES = frozenset(
    {OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.EXPIRED}
)


@dataclass(frozen=True)
class MarketSnapshot:
    """Immutable point-in-time market and account view for a bot trader."""

    best_bid_paise: Optional[int]
    best_ask_paise: Optional[int]
    mid_price_paise: Optional[float]
    spread_paise: Optional[int]
    depth: BookDepth
    account: Account
    open_orders: tuple[Order, ...]
    last_trade_price_paise: Optional[int]


@dataclass(frozen=True)
class OrderResult:
    """Outcome of a bid or ask submission without raising ExchangeError."""

    ok: bool
    order: Optional[Order] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class CancelResult:
    """Outcome of cancelling a single order, including counts."""

    ok: bool
    order_id: str
    cancelled_count: int
    order: Optional[Order] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class CancelAllResult:
    """Outcome of cancelling all open orders for the client's trader."""

    ok: bool
    attempted_count: int
    cancelled_count: int
    already_closed_count: int
    failed_count: int
    cancelled_orders: tuple[Order, ...] = ()
    errors: tuple[str, ...] = ()


class ExchangeClient:
    """Thin bot-facing adapter calling only public Exchange methods."""

    def __init__(self, exchange: Exchange, trader_id: str) -> None:
        if not isinstance(exchange, Exchange):
            raise InvalidOrderError(
                f"exchange must be an Exchange instance (got {exchange!r})"
            )
        if not isinstance(trader_id, str) or not trader_id.strip():
            raise InvalidOrderError("trader_id must be a non-empty string")

        self._exchange = exchange
        self._trader_id = trader_id
        self._session_id = uuid.uuid4().hex[:8]
        self._lock = threading.Lock()
        self._order_seq = 0
        self._fills: list[Fill] = []
        self._open_orders: dict[str, Order] = {}
        self._closed_order_ids: set[str] = set()
        self._subscribed = False
        self._try_subscribe()

    @property
    def exchange(self) -> Exchange:
        """The underlying Exchange instance."""
        return self._exchange

    @property
    def trader_id(self) -> str:
        """The trader ID managed by this client."""
        return self._trader_id

    @property
    def open_orders(self) -> tuple[Order, ...]:
        """Client's local view of open orders, sorted by ascending sequence."""
        with self._lock:
            orders = list(self._open_orders.values())
        orders.sort(key=lambda o: o.sequence)
        return tuple(orders)

    def register(self, cash_paise: int, shares: int = 0) -> Account:
        """Register this client's trader on the exchange and subscribe to fills."""
        account = self._exchange.register_trader(self._trader_id, cash_paise, shares)
        self._ensure_subscribed()
        return account

    def snapshot(self, depth_levels: int = 5) -> MarketSnapshot:
        """Read a consistent market, depth, account, open-order, and last-trade view."""
        best_bid, best_ask = self._exchange.get_best_bid_ask()
        if best_bid is not None and best_ask is not None:
            mid_price: Optional[float] = (best_bid + best_ask) / 2
            spread: Optional[int] = best_ask - best_bid
        else:
            mid_price = None
            spread = None

        depth = self._exchange.get_depth(levels=depth_levels)
        account = self._exchange.get_account(self._trader_id)
        open_orders = self._exchange.get_open_orders(self._trader_id)
        trades = self._exchange.get_trades(limit=1)
        last_trade_price = trades[-1].price_paise if trades else None

        return MarketSnapshot(
            best_bid_paise=best_bid,
            best_ask_paise=best_ask,
            mid_price_paise=mid_price,
            spread_paise=spread,
            depth=depth,
            account=account,
            open_orders=open_orders,
            last_trade_price_paise=last_trade_price,
        )

    def place_bid(self, price_paise: int, quantity: int) -> OrderResult:
        """Submit a BUY limit order with an auto-generated unique client_order_id."""
        return self._place_order(Side.BUY, price_paise, quantity)

    def place_ask(self, price_paise: int, quantity: int) -> OrderResult:
        """Submit a SELL limit order with an auto-generated unique client_order_id."""
        return self._place_order(Side.SELL, price_paise, quantity)

    def cancel(self, order_id: str) -> CancelResult:
        """Cancel one order; never raises for already-filled or already-cancelled orders."""
        try:
            cancelled = self._exchange.cancel_order(self._trader_id, order_id)
        except InvalidOrderError as exc:
            # Distinguish already-closed own orders from wrong-owner/invalid IDs.
            existing = self._lookup_own_closed_order(order_id)
            if existing is not None:
                self._mark_closed(order_id)
                return CancelResult(
                    ok=True,
                    order_id=order_id,
                    cancelled_count=0,
                    order=existing,
                    error=None,
                )
            return CancelResult(
                ok=False,
                order_id=str(order_id),
                cancelled_count=0,
                order=None,
                error=f"{type(exc).__name__}: {exc}",
            )
        except ExchangeError as exc:
            return CancelResult(
                ok=False,
                order_id=str(order_id),
                cancelled_count=0,
                order=None,
                error=f"{type(exc).__name__}: {exc}",
            )

        self._mark_closed(cancelled.order_id)
        return CancelResult(
            ok=True,
            order_id=cancelled.order_id,
            cancelled_count=1,
            order=cancelled,
            error=None,
        )

    def cancel_all(self) -> CancelAllResult:
        """Cancel every open order for this trader and return aggregate counts."""
        try:
            open_orders = self._exchange.get_open_orders(self._trader_id)
        except ExchangeError as exc:
            return CancelAllResult(
                ok=False,
                attempted_count=0,
                cancelled_count=0,
                already_closed_count=0,
                failed_count=1,
                errors=(f"{type(exc).__name__}: {exc}",),
            )

        cancelled_orders: list[Order] = []
        errors: list[str] = []
        cancelled_count = 0
        already_closed_count = 0
        failed_count = 0

        for order in open_orders:
            res = self.cancel(order.order_id)
            if res.cancelled_count == 1 and res.order is not None:
                cancelled_count += 1
                cancelled_orders.append(res.order)
            elif res.ok:
                already_closed_count += 1
            else:
                failed_count += 1
                if res.error is not None:
                    errors.append(res.error)

        return CancelAllResult(
            ok=(failed_count == 0),
            attempted_count=len(open_orders),
            cancelled_count=cancelled_count,
            already_closed_count=already_closed_count,
            failed_count=failed_count,
            cancelled_orders=tuple(cancelled_orders),
            errors=tuple(errors),
        )

    def drain_fills(self) -> tuple[Fill, ...]:
        """Return all locally queued Fill events and clear the local buffer."""
        with self._lock:
            drained = tuple(self._fills)
            self._fills.clear()
            return drained

    def resync(self) -> tuple[Order, ...]:
        """Rebuild the client's local open-order cache from the exchange."""
        self._ensure_subscribed()
        exchange_open = self._exchange.get_open_orders(self._trader_id)
        with self._lock:
            self._open_orders = {order.order_id: order for order in exchange_open}
            for order_id in self._open_orders:
                self._closed_order_ids.discard(order_id)
        return exchange_open

    def _place_order(self, side: Side, price_paise: int, quantity: int) -> OrderResult:
        self._try_subscribe()
        client_order_id = self._next_client_order_id(side)
        try:
            order = self._exchange.submit_limit_order(
                trader_id=self._trader_id,
                side=side,
                price_paise=price_paise,
                quantity=quantity,
                client_order_id=client_order_id,
            )
        except ExchangeError as exc:
            return OrderResult(
                ok=False,
                order=None,
                error=f"{type(exc).__name__}: {exc}",
            )

        with self._lock:
            if (
                order.status in _ACTIVE_STATUSES
                and order.order_id not in self._closed_order_ids
            ):
                self._open_orders[order.order_id] = order
            else:
                self._open_orders.pop(order.order_id, None)
                self._closed_order_ids.add(order.order_id)

        return OrderResult(ok=True, order=order, error=None)

    def _next_client_order_id(self, side: Side) -> str:
        with self._lock:
            self._order_seq += 1
            return f"{self._trader_id}-{self._session_id}-{side.value.lower()}-{self._order_seq}"

    def _on_fill(self, fill: Fill) -> None:
        with self._lock:
            self._fills.append(fill)
            if fill.remaining_quantity == 0:
                self._open_orders.pop(fill.order_id, None)
                self._closed_order_ids.add(fill.order_id)
            elif fill.order_id in self._open_orders:
                tracked = self._open_orders[fill.order_id]
                if fill.remaining_quantity < tracked.remaining_quantity:
                    self._open_orders[fill.order_id] = Order(
                        order_id=tracked.order_id,
                        client_order_id=tracked.client_order_id,
                        trader_id=tracked.trader_id,
                        side=tracked.side,
                        price_paise=tracked.price_paise,
                        quantity=tracked.quantity,
                        remaining_quantity=fill.remaining_quantity,
                        status=OrderStatus.PARTIALLY_FILLED,
                        sequence=tracked.sequence,
                    )

    def _mark_closed(self, order_id: str) -> None:
        with self._lock:
            self._open_orders.pop(order_id, None)
            self._closed_order_ids.add(order_id)

    def _lookup_own_closed_order(self, order_id: str) -> Optional[Order]:
        try:
            existing = self._exchange.get_order(order_id)
        except UnknownOrderError:
            return None
        if existing.trader_id == self._trader_id and existing.status in _CLOSED_STATUSES:
            return existing
        return None

    def _ensure_subscribed(self) -> None:
        with self._lock:
            if self._subscribed:
                return
            self._exchange.subscribe_fills(self._trader_id, self._on_fill)
            self._subscribed = True

    def _try_subscribe(self) -> None:
        try:
            self._ensure_subscribed()
        except ExchangeError:
            pass
