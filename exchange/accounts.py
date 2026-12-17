"""Immutable account balance operations: reserve, release, and settle.

All functions return new frozen Account copies without mutating inputs.
Money is always integer paise; share quantities are always whole integers.
"""

from dataclasses import replace
from typing import Optional

from exchange.errors import (
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    SelfTradeError,
)
from exchange.models import Account, Order, Side


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_positive_int(value: object, name: str) -> int:
    if not _is_strict_int(value) or value <= 0:  # type: ignore[operator]
        raise InvalidOrderError(f"{name} must be a positive integer (got {value!r})")
    return value  # type: ignore[return-value]


def _require_non_negative_int(value: object, name: str) -> int:
    if not _is_strict_int(value) or value < 0:  # type: ignore[operator]
        raise InvalidOrderError(
            f"{name} must be a non-negative integer (got {value!r})"
        )
    return value  # type: ignore[return-value]


def reserve_cash(account: Account, amount_paise: int) -> Account:
    """Reserve ``amount_paise`` from available cash for a buy order."""
    amount = _require_positive_int(amount_paise, "amount_paise")
    if account.available_cash_paise < amount:
        raise InsufficientCashError(
            f"Trader {account.trader_id!r} needs {amount} paise available, "
            f"has {account.available_cash_paise} paise"
        )
    return replace(account, reserved_cash_paise=account.reserved_cash_paise + amount)


def reserve_shares(account: Account, quantity: int) -> Account:
    """Reserve ``quantity`` whole shares from available shares for a sell order."""
    qty = _require_positive_int(quantity, "quantity")
    if account.available_shares < qty:
        raise InsufficientSharesError(
            f"Trader {account.trader_id!r} needs {qty} shares available, "
            f"has {account.available_shares} shares"
        )
    return replace(account, reserved_shares=account.reserved_shares + qty)


def release_cash(account: Account, amount_paise: int) -> Account:
    """Release ``amount_paise`` of reserved cash back to available cash."""
    amount = _require_non_negative_int(amount_paise, "amount_paise")
    if amount == 0:
        return account
    if account.reserved_cash_paise < amount:
        raise InsufficientCashError(
            f"Cannot release {amount} paise for {account.trader_id!r}; "
            f"only {account.reserved_cash_paise} paise reserved"
        )
    return replace(account, reserved_cash_paise=account.reserved_cash_paise - amount)


def release_shares(account: Account, quantity: int) -> Account:
    """Release ``quantity`` reserved shares back to available shares."""
    qty = _require_non_negative_int(quantity, "quantity")
    if qty == 0:
        return account
    if account.reserved_shares < qty:
        raise InsufficientSharesError(
            f"Cannot release {qty} shares for {account.trader_id!r}; "
            f"only {account.reserved_shares} shares reserved"
        )
    return replace(account, reserved_shares=account.reserved_shares - qty)


def reserve_for_order(
    account: Account, side: Side, price_paise: int, quantity: int
) -> Account:
    """Reserve cash (for BUY) or shares (for SELL) required by a limit order."""
    if not isinstance(side, Side):
        raise InvalidOrderError(f"side must be a Side enum member (got {side!r})")
    price = _require_positive_int(price_paise, "price_paise")
    qty = _require_positive_int(quantity, "quantity")

    if side is Side.BUY:
        return reserve_cash(account, price * qty)
    return reserve_shares(account, qty)


def release_for_order(account: Account, order: Order) -> Account:
    """Release reserved cash or shares backing an order's remaining quantity."""
    if order.remaining_quantity == 0:
        return account
    if order.side is Side.BUY:
        return release_cash(account, order.price_paise * order.remaining_quantity)
    return release_shares(account, order.remaining_quantity)


def settle_trade(
    buyer: Account,
    seller: Account,
    trade_price_paise: int,
    quantity: int,
    buyer_limit_price_paise: Optional[int] = None,
) -> tuple[Account, Account]:
    """Settle one trade between ``buyer`` and ``seller`` using reserved balances.

    When ``buyer_limit_price_paise`` exceeds ``trade_price_paise``, the buyer
    only pays ``trade_price_paise * quantity`` while the full reserved amount
    ``buyer_limit_price_paise * quantity`` is unreserved, returning the unused
    cash difference back to ``buyer.available_cash_paise``.
    """
    if buyer.trader_id == seller.trader_id:
        raise SelfTradeError(
            f"Cannot settle self-trade for trader {buyer.trader_id!r}"
        )

    trade_price = _require_positive_int(trade_price_paise, "trade_price_paise")
    qty = _require_positive_int(quantity, "quantity")
    limit_price = (
        trade_price
        if buyer_limit_price_paise is None
        else _require_positive_int(buyer_limit_price_paise, "buyer_limit_price_paise")
    )
    if limit_price < trade_price:
        raise InvalidOrderError(
            f"buyer_limit_price_paise ({limit_price}) cannot be below "
            f"trade_price_paise ({trade_price})"
        )

    trade_cost = trade_price * qty
    buyer_reserved_used = limit_price * qty

    if buyer.reserved_cash_paise < buyer_reserved_used:
        raise InsufficientCashError(
            f"Buyer {buyer.trader_id!r} has {buyer.reserved_cash_paise} paise reserved, "
            f"needs {buyer_reserved_used} paise"
        )
    if seller.reserved_shares < qty:
        raise InsufficientSharesError(
            f"Seller {seller.trader_id!r} has {seller.reserved_shares} shares reserved, "
            f"needs {qty} shares"
        )

    new_buyer = replace(
        buyer,
        cash_paise=buyer.cash_paise - trade_cost,
        reserved_cash_paise=buyer.reserved_cash_paise - buyer_reserved_used,
        shares=buyer.shares + qty,
    )
    new_seller = replace(
        seller,
        cash_paise=seller.cash_paise + trade_cost,
        shares=seller.shares - qty,
        reserved_shares=seller.reserved_shares - qty,
    )
    return (new_buyer, new_seller)
