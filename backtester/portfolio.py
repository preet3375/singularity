"""Local whole-share accounting. All monetary values are Decimal rupees."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
from types import MappingProxyType
from typing import Literal


# Keep accounting independent of the caller's decimal settings. Never round away
# part of a fee or price to make a fill affordable.
_MONEY = Context(prec=64)
_MONEY.traps[Inexact] = True


def _validate_money(name: str, value: Decimal) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative Decimal in INR")
    try:
        with localcontext(_MONEY) as context:
            context.create_decimal(value)
    except DecimalException as exc:
        raise ValueError(f"{name} exceeds accounting precision") from exc


@dataclass(frozen=True, slots=True)
class Fill:
    """One executed trade. Reuse its execution ID on every replay."""

    fill_id: str
    ticker: str
    side: Literal["BUY", "SELL"]
    quantity: int
    price: Decimal
    fee: Decimal

    def __post_init__(self) -> None:
        for name, value in (("fill_id", self.fill_id), ("ticker", self.ticker)):
            if not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"{name} must be nonblank without surrounding spaces")
        if self.side not in ("BUY", "SELL"):
            raise ValueError("side must be BUY or SELL")
        if type(self.quantity) is not int or self.quantity <= 0:
            raise ValueError("quantity must be a positive whole number of shares")
        _validate_money("price", self.price)
        if self.price == 0:
            raise ValueError("price must be positive")
        _validate_money("fee", self.fee)


class Portfolio:
    """Cash and open positions derived solely from accepted executions."""

    def __init__(self, starting_cash: Decimal) -> None:
        _validate_money("starting_cash", starting_cash)
        self._starting_cash = starting_cash
        self._cash = starting_cash
        self._positions: dict[str, int] = {}
        self._fills: dict[str, Fill] = {}

    @property
    def starting_cash(self) -> Decimal:
        """Fixed capital base for a run without deposits or withdrawals."""
        return self._starting_cash

    @property
    def cash(self) -> Decimal:
        return self._cash

    @property
    def positions(self) -> Mapping[str, int]:
        """Read-only snapshot. A missing ticker has zero shares."""
        return MappingProxyType(self._positions.copy())

    @property
    def fills(self) -> tuple[Fill, ...]:
        return tuple(self._fills.values())

    def apply_fill(self, fill: Fill) -> None:
        """Apply a completed execution once, after validating both balances."""
        if not isinstance(fill, Fill):
            raise TypeError("expected an executed Fill")
        if fill.fill_id in self._fills:
            raise ValueError(f"duplicate fill ID {fill.fill_id!r}")

        held = self._positions.get(fill.ticker, 0)
        buying = fill.side == "BUY"
        shares = held + fill.quantity if buying else held - fill.quantity
        if shares < 0:
            raise ValueError(f"insufficient shares of {fill.ticker}")

        try:
            with localcontext(_MONEY):
                gross = fill.price * fill.quantity
                cash = self._cash - gross if buying else self._cash + gross
                cash -= fill.fee
        except DecimalException as exc:
            raise ValueError("fill exceeds accounting precision") from exc
        if cash < 0:
            raise ValueError("insufficient cash including fee")

        self._cash = cash
        if shares:
            self._positions[fill.ticker] = shares
        else:
            del self._positions[fill.ticker]
        self._fills[fill.fill_id] = fill
