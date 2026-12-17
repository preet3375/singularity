"""End-to-end tests for Phase 1, Part 1.5 Exchange order management & interface."""

import pytest

import exchange
from exchange import (
    Account,
    BookDepth,
    Exchange,
    ExchangeError,
    Fill,
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    Order,
    OrderStatus,
    SelfTradeError,
    Side,
    Trade,
    UnknownOrderError,
    UnknownTraderError,
)


def test_package_exports() -> None:
    """Package exposes Exchange, models, and all domain exception classes."""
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


def test_full_order_lifecycle() -> None:
    ex = Exchange()
    alice = ex.register_trader("alice", 200_000, 0)
    bob = ex.register_trader("bob", 0, 10)
    assert isinstance(alice, Account)
    assert bob.shares == 10

    with pytest.raises(InvalidOrderError):
        ex.register_trader("alice", 1_000, 0)

    # Bob rests 10 shares @ 10_000
    sell_ord = ex.submit_limit_order("bob", Side.SELL, 10_000, 10, "b-1")
    assert sell_ord.status is OrderStatus.OPEN
    assert ex.get_best_bid_ask() == (None, 10_000)
    assert ex.get_open_orders("bob") == (sell_ord,)
    assert ex.get_account("bob").reserved_shares == 10

    # Alice partially fills 4 @ 10_000
    buy1 = ex.submit_limit_order("alice", Side.BUY, 10_000, 4, "a-1")
    assert buy1.status is OrderStatus.FILLED
    assert ex.get_order(sell_ord.order_id).status is OrderStatus.PARTIALLY_FILLED
    assert ex.get_order(sell_ord.order_id).remaining_quantity == 6

    # Alice fills remaining 6 @ 10_200 (executes at resting 10_000)
    buy2 = ex.submit_limit_order("alice", Side.BUY, 10_200, 6, "a-2")
    assert buy2.status is OrderStatus.FILLED
    assert ex.get_open_orders("bob") == ()
    assert ex.get_best_bid_ask() == (None, None)
    assert ex.get_depth() == BookDepth(bids=(), asks=())

    trades = ex.get_trades()
    assert len(trades) == 2
    assert all(isinstance(t, Trade) for t in trades)
    assert ex.get_trades(limit=1) == (trades[-1],)

    # Balances and fill queues
    assert ex.get_account("alice") == Account("alice", cash_paise=100_000, shares=10)
    assert ex.get_account("bob") == Account("bob", cash_paise=100_000, shares=0)

    bob_fills = ex.poll_fills("bob")
    assert len(bob_fills) == 2
    assert all(isinstance(f, Fill) and f.role == "MAKER" for f in bob_fills)
    assert ex.poll_fills("bob") == ()

    alice_fills = ex.poll_fills("alice")
    assert len(alice_fills) == 2
    assert all(f.role == "TAKER" for f in alice_fills)


def test_insufficient_cash_and_shares_leave_state_unchanged() -> None:
    ex = Exchange()
    ex.register_trader("alice", 10_000, 0)
    ex.register_trader("bob", 0, 2)

    with pytest.raises(InsufficientCashError):
        ex.submit_limit_order("alice", Side.BUY, 6_000, 2, "a-1")
    with pytest.raises(InsufficientSharesError):
        ex.submit_limit_order("bob", Side.SELL, 5_000, 3, "b-1")

    assert ex.get_account("alice") == Account("alice", cash_paise=10_000, shares=0)
    assert ex.get_account("bob") == Account("bob", cash_paise=0, shares=2)
    assert ex.get_best_bid_ask() == (None, None)

    # Client order ID was not consumed by rejected requests
    ok = ex.submit_limit_order("alice", Side.BUY, 5_000, 2, "a-1")
    assert ok.status is OrderStatus.OPEN


def test_duplicate_submit_idempotency_and_conflict() -> None:
    ex = Exchange()
    ex.register_trader("alice", 100_000, 0)
    ex.register_trader("bob", 0, 10)

    first = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "dup-1")
    # Exact retry returns original order without re-reserving funds
    retry = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "dup-1")
    assert retry == first
    assert ex.get_account("alice").reserved_cash_paise == 50_000
    assert len(ex.get_open_orders("alice")) == 1

    # Conflicting reuse with different price, quantity, or side raises InvalidOrderError
    with pytest.raises(InvalidOrderError):
        ex.submit_limit_order("alice", Side.BUY, 10_100, 5, "dup-1")
    with pytest.raises(InvalidOrderError):
        ex.submit_limit_order("alice", Side.BUY, 10_000, 6, "dup-1")
    with pytest.raises(InvalidOrderError):
        ex.submit_limit_order("alice", Side.SELL, 10_000, 5, "dup-1")

    # Even after partial fill, retry returns the current snapshot of that order
    ex.submit_limit_order("bob", Side.SELL, 10_000, 2, "b-1")
    retry_after_fill = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "dup-1")
    assert retry_after_fill.order_id == first.order_id
    assert retry_after_fill.status is OrderStatus.PARTIALLY_FILLED
    assert retry_after_fill.remaining_quantity == 3


def test_cancel_after_partial_fill_and_wrong_owner() -> None:
    ex = Exchange()
    ex.register_trader("alice", 100_000, 0)
    ex.register_trader("bob", 0, 10)

    buy_order = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1")
    ex.submit_limit_order("bob", Side.SELL, 10_000, 2, "b-1")

    # Wrong owner cannot cancel
    with pytest.raises(InvalidOrderError):
        ex.cancel_order("bob", buy_order.order_id)
    assert ex.get_order(buy_order.order_id).status is OrderStatus.PARTIALLY_FILLED

    # Owner cancels remaining 3 shares -> releases 30_000 paise
    cancelled = ex.cancel_order("alice", buy_order.order_id)
    assert cancelled.status is OrderStatus.CANCELLED
    assert cancelled.remaining_quantity == 3
    assert ex.get_open_orders("alice") == ()
    assert ex.get_best_bid_ask() == (None, None)
    assert ex.get_account("alice") == Account("alice", cash_paise=80_000, shares=2)

    # Cannot cancel again
    with pytest.raises(InvalidOrderError):
        ex.cancel_order("alice", buy_order.order_id)
    with pytest.raises(UnknownOrderError):
        ex.cancel_order("alice", "ord-999")
    with pytest.raises(UnknownTraderError):
        ex.cancel_order("nobody", buy_order.order_id)


def test_self_trade_rejection_changes_nothing() -> None:
    ex = Exchange()
    ex.register_trader("alice", 100_000, 10)
    resting = ex.submit_limit_order("alice", Side.SELL, 10_000, 4, "a-sell")

    with pytest.raises(SelfTradeError):
        ex.submit_limit_order("alice", Side.BUY, 10_000, 2, "a-buy")

    assert ex.get_account("alice") == Account(
        "alice", cash_paise=100_000, shares=10, reserved_shares=4
    )
    assert ex.get_open_orders("alice") == (resting,)
    assert ex.get_trades() == ()


def test_callback_failure_does_not_corrupt_state() -> None:
    ex = Exchange()
    ex.register_trader("alice", 100_000, 0)
    ex.register_trader("bob", 0, 10)

    alice_received: list[Fill] = []

    def broken_bob_cb(_fill: Fill) -> None:
        raise RuntimeError("callback crashed!")

    ex.subscribe_fills("bob", broken_bob_cb)
    ex.subscribe_fills("alice", alice_received.append)

    ex.submit_limit_order("bob", Side.SELL, 10_000, 5, "b-1")
    buy = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1")

    assert buy.status is OrderStatus.FILLED
    assert len(alice_received) == 1
    assert alice_received[0].quantity == 5
    assert ex.get_account("alice") == Account("alice", cash_paise=50_000, shares=5)
    assert ex.get_account("bob") == Account("bob", cash_paise=50_000, shares=5)


def test_callback_placing_new_order_safely() -> None:
    ex = Exchange()
    ex.register_trader("alice", 100_000, 0)
    ex.register_trader("bob", 100_000, 10)
    ex.register_trader("carol", 100_000, 0)

    bob_fills: list[Fill] = []
    carol_fills: list[Fill] = []

    def bob_re_quote(fill: Fill) -> None:
        bob_fills.append(fill)
        if fill.role == "MAKER":
            # Triggering order is already fully settled before callback runs
            assert ex.get_account("bob").cash_paise == 150_000
            assert ex.get_best_bid_ask() == (9_900, None)
            # Re-submit a new SELL order from inside the callback, hitting Carol's bid
            ex.submit_limit_order("bob", Side.SELL, 9_900, 3, "b-requote")

    ex.subscribe_fills("bob", bob_re_quote)
    ex.subscribe_fills("carol", carol_fills.append)

    ex.submit_limit_order("carol", Side.BUY, 9_900, 3, "c-1")
    ex.submit_limit_order("bob", Side.SELL, 10_000, 5, "b-1")
    alice_buy = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1")

    assert alice_buy.status is OrderStatus.FILLED
    assert len(bob_fills) == 2
    assert len(carol_fills) == 1
    assert len(ex.get_trades()) == 2
    assert ex.get_account("alice") == Account("alice", cash_paise=50_000, shares=5)
    assert ex.get_account("carol") == Account("carol", cash_paise=70_300, shares=3)
    assert ex.get_account("bob") == Account("bob", cash_paise=179_700, shares=2)
