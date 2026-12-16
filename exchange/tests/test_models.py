"""Unit tests for Phase 1, Part 1.2 immutable data models and validation."""

from dataclasses import FrozenInstanceError, replace
import pytest

from exchange import (
    Account,
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    Order,
    OrderStatus,
    SelfTradeError,
    Side,
    Trade,
)


def test_enums() -> None:
    assert Side.BUY == "BUY"
    assert Side.SELL == "SELL"
    assert list(Side) == [Side.BUY, Side.SELL]

    assert OrderStatus.OPEN == "OPEN"
    assert OrderStatus.PARTIALLY_FILLED == "PARTIALLY_FILLED"
    assert OrderStatus.FILLED == "FILLED"
    assert OrderStatus.CANCELLED == "CANCELLED"


def test_valid_order_and_immutability() -> None:
    order = Order(
        order_id="ord-1",
        client_order_id="cid-1",
        trader_id="bot_1",
        side=Side.BUY,
        price_paise=10_500,
        quantity=10,
        remaining_quantity=10,
        status=OrderStatus.OPEN,
        sequence=1,
    )
    assert order.filled_quantity == 0

    with pytest.raises(FrozenInstanceError):
        order.price_paise = 11_000  # type: ignore[misc]

    partial = replace(
        order,
        remaining_quantity=4,
        status=OrderStatus.PARTIALLY_FILLED,
    )
    assert order.remaining_quantity == 10
    assert partial.remaining_quantity == 4
    assert partial.filled_quantity == 6

    filled = replace(partial, remaining_quantity=0, status=OrderStatus.FILLED)
    assert filled.filled_quantity == 10

    cancelled = replace(partial, status=OrderStatus.CANCELLED)
    assert cancelled.status is OrderStatus.CANCELLED
    assert cancelled.remaining_quantity == 4


@pytest.mark.parametrize(
    "overrides",
    [
        {"order_id": ""},
        {"client_order_id": "   "},
        {"trader_id": ""},
        {"side": "BUY"},
        {"price_paise": 0},
        {"price_paise": -100},
        {"price_paise": 100.5},
        {"price_paise": True},
        {"quantity": 0},
        {"quantity": -1},
        {"quantity": 2.0},
        {"quantity": True},
        {"remaining_quantity": -1},
        {"remaining_quantity": 11},
        {"remaining_quantity": 5.0},
        {"remaining_quantity": False},
        {"sequence": -1},
        {"sequence": True},
        {"status": "OPEN"},
        # Status vs remaining_quantity mismatches:
        {"status": OrderStatus.OPEN, "remaining_quantity": 5},
        {"status": OrderStatus.PARTIALLY_FILLED, "remaining_quantity": 10},
        {"status": OrderStatus.PARTIALLY_FILLED, "remaining_quantity": 0},
        {"status": OrderStatus.FILLED, "remaining_quantity": 1},
        {"status": OrderStatus.CANCELLED, "remaining_quantity": 0},
    ],
)
def test_invalid_order_raises(overrides: dict) -> None:
    base = {
        "order_id": "ord-1",
        "client_order_id": "cid-1",
        "trader_id": "bot_1",
        "side": Side.BUY,
        "price_paise": 10_000,
        "quantity": 10,
        "remaining_quantity": 10,
        "status": OrderStatus.OPEN,
        "sequence": 1,
    }
    base.update(overrides)
    with pytest.raises(InvalidOrderError):
        Order(**base)  # type: ignore[arg-type]


def test_valid_trade_and_immutability() -> None:
    trade = Trade(
        trade_id="trd-1",
        price_paise=10_500,
        quantity=5,
        buyer_id="bot_1",
        seller_id="bot_2",
        buy_order_id="ord-1",
        sell_order_id="ord-2",
        sequence=2,
    )
    assert trade.price_paise == 10_500
    assert trade.quantity == 5

    with pytest.raises(FrozenInstanceError):
        trade.quantity = 6  # type: ignore[misc]


@pytest.mark.parametrize(
    "overrides,expected_exc",
    [
        ({"trade_id": ""}, InvalidOrderError),
        ({"price_paise": 0}, InvalidOrderError),
        ({"price_paise": 10.5}, InvalidOrderError),
        ({"price_paise": True}, InvalidOrderError),
        ({"quantity": 0}, InvalidOrderError),
        ({"quantity": -2}, InvalidOrderError),
        ({"quantity": 1.5}, InvalidOrderError),
        ({"quantity": True}, InvalidOrderError),
        ({"buyer_id": ""}, InvalidOrderError),
        ({"seller_id": ""}, InvalidOrderError),
        ({"buy_order_id": ""}, InvalidOrderError),
        ({"sell_order_id": ""}, InvalidOrderError),
        ({"sequence": -1}, InvalidOrderError),
        ({"sequence": False}, InvalidOrderError),
        ({"buyer_id": "bot_1", "seller_id": "bot_1"}, SelfTradeError),
        ({"buy_order_id": "ord-1", "sell_order_id": "ord-1"}, SelfTradeError),
    ],
)
def test_invalid_trade_raises(
    overrides: dict, expected_exc: type[Exception]
) -> None:
    base = {
        "trade_id": "trd-1",
        "price_paise": 10_500,
        "quantity": 5,
        "buyer_id": "bot_1",
        "seller_id": "bot_2",
        "buy_order_id": "ord-1",
        "sell_order_id": "ord-2",
        "sequence": 2,
    }
    base.update(overrides)
    with pytest.raises(expected_exc):
        Trade(**base)  # type: ignore[arg-type]


def test_valid_account_and_derived_available_values() -> None:
    acct = Account(
        trader_id="bot_1",
        cash_paise=100_000,
        reserved_cash_paise=25_000,
        shares=20,
        reserved_shares=5,
    )
    assert acct.available_cash_paise == 75_000
    assert acct.available_shares == 15

    with pytest.raises(FrozenInstanceError):
        acct.cash_paise = 200_000  # type: ignore[misc]

    updated = replace(acct, reserved_cash_paise=40_000)
    assert acct.available_cash_paise == 75_000
    assert updated.available_cash_paise == 60_000


@pytest.mark.parametrize(
    "overrides,expected_exc",
    [
        ({"trader_id": ""}, InvalidOrderError),
        ({"cash_paise": 100.0}, InvalidOrderError),
        ({"cash_paise": True}, InvalidOrderError),
        ({"reserved_cash_paise": 10.5}, InvalidOrderError),
        ({"shares": 1.0}, InvalidOrderError),
        ({"reserved_shares": False}, InvalidOrderError),
        ({"cash_paise": -1}, InsufficientCashError),
        ({"reserved_cash_paise": -1}, InsufficientCashError),
        ({"cash_paise": 100, "reserved_cash_paise": 101}, InsufficientCashError),
        ({"shares": -1}, InsufficientSharesError),
        ({"reserved_shares": -1}, InsufficientSharesError),
        ({"shares": 5, "reserved_shares": 6}, InsufficientSharesError),
    ],
)
def test_invalid_account_raises(
    overrides: dict, expected_exc: type[Exception]
) -> None:
    base = {
        "trader_id": "bot_1",
        "cash_paise": 100_000,
        "reserved_cash_paise": 0,
        "shares": 10,
        "reserved_shares": 0,
    }
    base.update(overrides)
    with pytest.raises(expected_exc):
        Account(**base)  # type: ignore[arg-type]
