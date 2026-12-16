"""Public Python interface contract for the Singularity simulated exchange.

Architecture notes:
- Single stock only.
- All prices and cash amounts are integers in paise (1 INR = 100 paise).
- All quantities are whole shares (positive integers).
- Bots interact directly with this class in Python; no HTTP/web server is used.
- All return values are read-only copies, never mutable internal exchange state.
- Concrete immutable data model classes will be added in Phase 1, Part 1.2.
"""

from typing import Any, Callable, Literal, Optional

Side = Literal["BUY", "SELL"]
FillCallback = Callable[[Any], None]


class Exchange:
    """Contract for the single-stock simulated exchange.

    Method bodies are intentionally stubbed with ``NotImplementedError`` in Part 1.1.
    Data model classes, order book, and matching logic are added in subsequent parts.
    """

    def __init__(self, symbol: str = "SING") -> None:
        """Initialize an exchange instance for a single simulated stock.

        Args:
            symbol: Ticker identifier for the single stock traded on this exchange.
        """
        self.symbol = symbol

    def register_trader(
        self,
        trader_id: str,
        initial_cash_paise: int,
        initial_shares: int = 0,
    ) -> Any:
        """Register a trader account with starting virtual cash and shares.

        Args:
            trader_id: Unique non-empty identifier for the trader or bot.
            initial_cash_paise: Starting cash balance in integer paise (>= 0).
            initial_shares: Starting whole-share inventory (>= 0).

        Returns:
            A read-only snapshot of the newly created trader account.

        Raises:
            InvalidOrderError: If ``trader_id`` is invalid/already registered or
                initial balances are negative or non-integer.
        """
        raise NotImplementedError

    def submit_limit_order(
        self,
        trader_id: str,
        side: Side,
        price_paise: int,
        quantity: int,
        client_order_id: str,
    ) -> Any:
        """Submit a limit order for the exchange's single stock.

        Idempotent per ``(trader_id, client_order_id)``: retrying with the same
        client order ID returns the existing order snapshot without creating a
        duplicate order.

        Args:
            trader_id: Registered trader placing the order.
            side: ``"BUY"`` or ``"SELL"``.
            price_paise: Limit price in integer paise (> 0).
            quantity: Order size in whole shares (> 0).
            client_order_id: Caller-supplied unique ID for safe retries.

        Returns:
            A read-only snapshot of the accepted (and possibly filled/partially
            filled) order.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
            InvalidOrderError: If side, price, quantity, or ``client_order_id``
                is invalid, or if ``client_order_id`` is reused with conflicting
                order parameters.
            InsufficientCashError: If a ``"BUY"`` order exceeds available cash.
            InsufficientSharesError: If a ``"SELL"`` order exceeds available shares.
            SelfTradeError: If the order would cross a resting order owned by the
                same trader.
        """
        raise NotImplementedError

    def cancel_order(self, trader_id: str, order_id: str) -> Any:
        """Cancel an open or partially filled order and release reserved funds/shares.

        Args:
            trader_id: Registered trader requesting the cancellation.
            order_id: Exchange-assigned ID of the order to cancel.

        Returns:
            A read-only snapshot of the cancelled order.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
            UnknownOrderError: If ``order_id`` does not exist.
            InvalidOrderError: If the order belongs to another trader or is already
                in a terminal state (filled or cancelled).
        """
        raise NotImplementedError

    def get_order(self, order_id: str) -> Any:
        """Fetch a read-only snapshot of a single order by exchange order ID.

        Args:
            order_id: Exchange-assigned order identifier.

        Returns:
            A read-only order snapshot.

        Raises:
            UnknownOrderError: If ``order_id`` does not exist.
        """
        raise NotImplementedError

    def get_open_orders(self, trader_id: str) -> tuple[Any, ...]:
        """List all currently open or partially filled orders for a trader.

        Args:
            trader_id: Registered trader identifier.

        Returns:
            An immutable tuple of read-only order snapshots.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
        """
        raise NotImplementedError

    def get_best_bid_ask(self) -> tuple[Optional[int], Optional[int]]:
        """Return the current top-of-book prices in paise.

        Returns:
            A ``(best_bid_paise, best_ask_paise)`` tuple where each element is an
            integer price in paise, or ``None`` if that side of the book is empty.
        """
        raise NotImplementedError

    def get_depth(self, levels: int = 5) -> Any:
        """Return aggregated order book depth up to ``levels`` price levels per side.

        Args:
            levels: Maximum number of price levels to return per side (> 0).

        Returns:
            A read-only order book depth snapshot containing bid and ask levels
            ordered from best price outward.

        Raises:
            InvalidOrderError: If ``levels`` is not a positive integer.
        """
        raise NotImplementedError

    def get_account(self, trader_id: str) -> Any:
        """Fetch a trader's current balances and reserved holdings.

        Args:
            trader_id: Registered trader identifier.

        Returns:
            A read-only account snapshot with available and reserved cash (paise)
            and whole shares.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
        """
        raise NotImplementedError

    def get_trades(self, limit: Optional[int] = None) -> tuple[Any, ...]:
        """Fetch executed trades in chronological order (or most recent ``limit``).

        Args:
            limit: Optional positive maximum number of recent trades to return.

        Returns:
            An immutable tuple of read-only trade snapshots.

        Raises:
            InvalidOrderError: If ``limit`` is provided and is not a positive integer.
        """
        raise NotImplementedError

    def subscribe_fills(self, trader_id: str, callback: FillCallback) -> None:
        """Register a callback to receive push notifications when orders fill.

        The exchange invokes ``callback(fill_event)`` with a read-only fill
        notification whenever a trade executes on one of ``trader_id``'s orders.

        Args:
            trader_id: Registered trader identifier.
            callback: Callable accepting a single read-only fill notification object.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
            InvalidOrderError: If ``callback`` is not callable.
        """
        raise NotImplementedError

    def poll_fills(self, trader_id: str) -> tuple[Any, ...]:
        """Retrieve and clear unread fill notifications for a trader.

        Provides a pull-based alternative (or complement) to ``subscribe_fills``
        for bots running in a deterministic step loop.

        Args:
            trader_id: Registered trader identifier.

        Returns:
            An immutable tuple of read-only fill notifications in execution order.

        Raises:
            UnknownTraderError: If ``trader_id`` is not registered.
        """
        raise NotImplementedError
