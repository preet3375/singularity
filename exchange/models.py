"""Immutable domain data models for the Singularity simulated exchange.

Design rules:
- Single stock only.
- Money (prices and cash) is represented as integers in paise (1 INR = 100 paise).
- Share quantities are whole-number integers.
- Ordering priority uses monotonically increasing integer sequence numbers
  rather than wall-clock timestamps.
- All model instances are frozen; any state change produces a new copy.
"""

from dataclasses import dataclass
from enum import StrEnum

from exchange.errors import (
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    SelfTradeError,
)


def _is_strict_int(value: object) -> bool:
    """Return True only for genuine ints (rejecting bools and floats)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _require_non_empty_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidOrderError(f"{field_name} must be a non-empty string")
    return value


def _require_positive_int(value: object, field_name: str) -> int:
    if not _is_strict_int(value) or value <= 0:  # type: ignore[operator]
        raise InvalidOrderError(
            f"{field_name} must be a positive integer (got {value!r})"
        )
    return value  # type: ignore[return-value]


def _require_non_negative_int(value: object, field_name: str) -> int:
    if not _is_strict_int(value) or value < 0:  # type: ignore[operator]
        raise InvalidOrderError(
            f"{field_name} must be a non-negative integer (got {value!r})"
        )
    return value  # type: ignore[return-value]


class Side(StrEnum):
    """Order direction: BUY (bid) or SELL (ask)."""

    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(StrEnum):
    """Lifecycle states of an order."""

    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class Order:
    """Immutable snapshot of an order on the exchange."""

    order_id: str
    client_order_id: str
    trader_id: str
    side: Side
    price_paise: int
    quantity: int
    remaining_quantity: int
    status: OrderStatus
    sequence: int
    is_market: bool = False

    def __post_init__(self) -> None:
        _require_non_empty_str(self.order_id, "order_id")
        _require_non_empty_str(self.client_order_id, "client_order_id")
        _require_non_empty_str(self.trader_id, "trader_id")
        if not isinstance(self.side, Side):
            raise InvalidOrderError(
                f"side must be a Side enum member (got {self.side!r})"
            )
        if type(self.is_market) is not bool:
            raise InvalidOrderError("is_market must be boolean")
        if self.is_market:
            if not _is_strict_int(self.price_paise) or self.price_paise != 0:
                raise InvalidOrderError("Market orders require a zero placeholder")
            if self.status in (OrderStatus.CANCELLED, OrderStatus.PARTIALLY_FILLED):
                raise InvalidOrderError("Market orders cannot rest or be cancelled")
        else:
            _require_positive_int(self.price_paise, "price_paise")
        if self.status is OrderStatus.EXPIRED and (not self.is_market or not self.remaining_quantity):
            raise InvalidOrderError("Only market remainders expire")
        _require_positive_int(self.quantity, "quantity")
        _require_non_negative_int(self.remaining_quantity, "remaining_quantity")
        if self.remaining_quantity > self.quantity:
            raise InvalidOrderError(
                f"remaining_quantity ({self.remaining_quantity}) cannot exceed "
                f"quantity ({self.quantity})"
            )
        if not isinstance(self.status, OrderStatus):
            raise InvalidOrderError(
                f"status must be an OrderStatus enum member (got {self.status!r})"
            )
        _require_non_negative_int(self.sequence, "sequence")
        self._validate_status_consistency()

    def _validate_status_consistency(self) -> None:
        if self.status is OrderStatus.OPEN:
            if self.remaining_quantity != self.quantity:
                raise InvalidOrderError(
                    "OPEN order must have remaining_quantity equal to quantity"
                )
        elif self.status is OrderStatus.PARTIALLY_FILLED:
            if not (0 < self.remaining_quantity < self.quantity):
                raise InvalidOrderError(
                    "PARTIALLY_FILLED order must have 0 < remaining_quantity < quantity"
                )
        elif self.status is OrderStatus.FILLED:
            if self.remaining_quantity != 0:
                raise InvalidOrderError(
                    "FILLED order must have remaining_quantity equal to 0"
                )
        elif self.status is OrderStatus.CANCELLED:
            if not (0 < self.remaining_quantity <= self.quantity):
                raise InvalidOrderError(
                    "CANCELLED order must have 0 < remaining_quantity <= quantity"
                )

    @property
    def filled_quantity(self) -> int:
        """Whole shares already executed for this order."""
        return self.quantity - self.remaining_quantity


@dataclass(frozen=True)
class Trade:
    """Immutable record of an executed trade between a buyer and a seller."""

    trade_id: str
    price_paise: int
    quantity: int
    buyer_id: str
    seller_id: str
    buy_order_id: str
    sell_order_id: str
    sequence: int

    def __post_init__(self) -> None:
        _require_non_empty_str(self.trade_id, "trade_id")
        _require_positive_int(self.price_paise, "price_paise")
        _require_positive_int(self.quantity, "quantity")
        _require_non_empty_str(self.buyer_id, "buyer_id")
        _require_non_empty_str(self.seller_id, "seller_id")
        _require_non_empty_str(self.buy_order_id, "buy_order_id")
        _require_non_empty_str(self.sell_order_id, "sell_order_id")
        if self.buyer_id == self.seller_id:
            raise SelfTradeError(
                f"buyer_id and seller_id cannot be the same ({self.buyer_id!r})"
            )
        if self.buy_order_id == self.sell_order_id:
            raise SelfTradeError(
                f"buy_order_id and sell_order_id cannot be the same ({self.buy_order_id!r})"
            )
        _require_non_negative_int(self.sequence, "sequence")


@dataclass(frozen=True)
class Account:
    """Immutable snapshot of a trader's virtual cash and share balances."""

    trader_id: str
    cash_paise: int
    reserved_cash_paise: int = 0
    shares: int = 0
    reserved_shares: int = 0

    def __post_init__(self) -> None:
        _require_non_empty_str(self.trader_id, "trader_id")
        if not _is_strict_int(self.cash_paise):
            raise InvalidOrderError(
                f"cash_paise must be an integer (got {self.cash_paise!r})"
            )
        if not _is_strict_int(self.reserved_cash_paise):
            raise InvalidOrderError(
                f"reserved_cash_paise must be an integer (got {self.reserved_cash_paise!r})"
            )
        if not _is_strict_int(self.shares):
            raise InvalidOrderError(
                f"shares must be an integer (got {self.shares!r})"
            )
        if not _is_strict_int(self.reserved_shares):
            raise InvalidOrderError(
                f"reserved_shares must be an integer (got {self.reserved_shares!r})"
            )

        if self.cash_paise < 0 or self.reserved_cash_paise < 0:
            raise InsufficientCashError(
                "cash_paise and reserved_cash_paise cannot be negative"
            )
        if self.reserved_cash_paise > self.cash_paise:
            raise InsufficientCashError(
                f"reserved_cash_paise ({self.reserved_cash_paise}) cannot exceed "
                f"cash_paise ({self.cash_paise})"
            )

        if self.shares < 0 or self.reserved_shares < 0:
            raise InsufficientSharesError(
                "shares and reserved_shares cannot be negative"
            )
        if self.reserved_shares > self.shares:
            raise InsufficientSharesError(
                f"reserved_shares ({self.reserved_shares}) cannot exceed "
                f"shares ({self.shares})"
            )

    @property
    def available_cash_paise(self) -> int:
        """Unreserved cash (in paise) available for new buy orders."""
        return self.cash_paise - self.reserved_cash_paise

    @property
    def available_shares(self) -> int:
        """Unreserved whole shares available for new sell orders."""
        return self.shares - self.reserved_shares


@dataclass(frozen=True)
class Fill:
    """Immutable fill notification delivered to a trader on execution."""

    trade_id: str
    order_id: str
    client_order_id: str
    trader_id: str
    side: Side
    price_paise: int
    quantity: int
    remaining_quantity: int
    sequence: int
    role: str

    def __post_init__(self) -> None:
        _require_non_empty_str(self.trade_id, "trade_id")
        _require_non_empty_str(self.order_id, "order_id")
        _require_non_empty_str(self.client_order_id, "client_order_id")
        _require_non_empty_str(self.trader_id, "trader_id")
        if not isinstance(self.side, Side):
            raise InvalidOrderError(
                f"side must be a Side enum member (got {self.side!r})"
            )
        _require_positive_int(self.price_paise, "price_paise")
        _require_positive_int(self.quantity, "quantity")
        _require_non_negative_int(self.remaining_quantity, "remaining_quantity")
        _require_non_negative_int(self.sequence, "sequence")
        if self.role not in {"MAKER", "TAKER"}:
            raise InvalidOrderError(
                f"role must be 'MAKER' or 'TAKER' (got {self.role!r})"
            )
