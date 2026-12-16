"""Contract tests for Phase 1, Part 1.1: package imports, methods, and stubs."""

import pytest

import exchange
from exchange import (
    Exchange,
    ExchangeError,
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    SelfTradeError,
    UnknownOrderError,
    UnknownTraderError,
)


def test_package_exports() -> None:
    """Package exposes Exchange and all domain exception classes."""
    assert hasattr(exchange, "Exchange")
    assert exchange.Exchange is Exchange
    for exc_cls in (
        ExchangeError,
        InvalidOrderError,
        InsufficientCashError,
        InsufficientSharesError,
        UnknownTraderError,
        UnknownOrderError,
        SelfTradeError,
    ):
        assert issubclass(exc_cls, ExchangeError)
        assert issubclass(exc_cls, Exception)


def test_exchange_methods_exist() -> None:
    """Exchange class defines every contracted method."""
    expected_methods = [
        "register_trader",
        "submit_limit_order",
        "cancel_order",
        "get_order",
        "get_open_orders",
        "get_best_bid_ask",
        "get_depth",
        "get_account",
        "get_trades",
        "subscribe_fills",
        "poll_fills",
    ]
    ex = Exchange()
    assert ex.symbol == "SING"
    for method_name in expected_methods:
        method = getattr(ex, method_name, None)
        assert callable(method), f"Missing or non-callable method: {method_name}"


def test_stubs_raise_not_implemented() -> None:
    """All contract stubs raise NotImplementedError until implemented."""
    ex = Exchange()

    with pytest.raises(NotImplementedError):
        ex.register_trader("bot_1", 100_000, 10)

    with pytest.raises(NotImplementedError):
        ex.submit_limit_order("bot_1", "BUY", 10_000, 5, "cid-1")

    with pytest.raises(NotImplementedError):
        ex.cancel_order("bot_1", "ord-1")

    with pytest.raises(NotImplementedError):
        ex.get_order("ord-1")

    with pytest.raises(NotImplementedError):
        ex.get_open_orders("bot_1")

    with pytest.raises(NotImplementedError):
        ex.get_best_bid_ask()

    with pytest.raises(NotImplementedError):
        ex.get_depth(levels=5)

    with pytest.raises(NotImplementedError):
        ex.get_account("bot_1")

    with pytest.raises(NotImplementedError):
        ex.get_trades(limit=10)

    with pytest.raises(NotImplementedError):
        ex.subscribe_fills("bot_1", lambda _fill: None)

    with pytest.raises(NotImplementedError):
        ex.poll_fills("bot_1")
