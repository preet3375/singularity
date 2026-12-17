"""Unit tests for Phase 1, Part 1.3 single-stock limit OrderBook."""

import pytest

from exchange import (
    BookDepth,
    InvalidOrderError,
    Order,
    OrderBook,
    OrderStatus,
    Side,
    UnknownOrderError,
)


def _make_order(
    order_id: str,
    side: Side,
    price_paise: int,
    quantity: int,
    sequence: int,
    *,
    trader_id: str = "bot_1",
    remaining_quantity: int | None = None,
    status: OrderStatus = OrderStatus.OPEN,
) -> Order:
    rem = quantity if remaining_quantity is None else remaining_quantity
    return Order(
        order_id=order_id,
        client_order_id=f"c-{order_id}",
        trader_id=trader_id,
        side=side,
        price_paise=price_paise,
        quantity=quantity,
        remaining_quantity=rem,
        status=status,
        sequence=sequence,
    )


def test_empty_book() -> None:
    book = OrderBook()
    assert book.best_bid() is None
    assert book.best_ask() is None
    assert book.best_bid_ask() == (None, None)
    assert book.peek_best(Side.BUY) is None
    assert book.peek_best(Side.SELL) is None
    assert book.get_depth() == BookDepth(bids=(), asks=())
    with pytest.raises(UnknownOrderError):
        book.get_order("missing")


def test_price_priority_bids_and_asks() -> None:
    book = OrderBook()
    b_low = _make_order("b1", Side.BUY, 10_000, 5, sequence=1)
    b_high = _make_order("b2", Side.BUY, 10_200, 3, sequence=2)
    b_mid = _make_order("b3", Side.BUY, 10_100, 4, sequence=3)

    a_high = _make_order("a1", Side.SELL, 10_500, 6, sequence=4)
    a_low = _make_order("a2", Side.SELL, 10_300, 2, sequence=5)
    a_mid = _make_order("a3", Side.SELL, 10_400, 7, sequence=6)

    for order in (b_low, b_high, b_mid, a_high, a_low, a_mid):
        book.add_order(order)

    assert book.best_bid() == 10_200
    assert book.best_ask() == 10_300
    assert book.best_bid_ask() == (10_200, 10_300)
    assert book.peek_best(Side.BUY) == b_high
    assert book.peek_best(Side.SELL) == a_low
    assert book.get_order("b3") == b_mid


def test_time_priority_ties_at_same_price() -> None:
    book = OrderBook()
    o1 = _make_order("o1", Side.BUY, 10_000, 5, sequence=1)
    o2 = _make_order("o2", Side.BUY, 10_000, 8, sequence=2)
    o3 = _make_order("o3", Side.BUY, 10_000, 3, sequence=3)

    book.add_order(o1)
    book.add_order(o2)
    book.add_order(o3)

    assert book.peek_best(Side.BUY) == o1

    # Partially fill o1: still keeps front priority at 10_000
    o1_partial = book.reduce_order("o1", 2)
    assert o1_partial.remaining_quantity == 3
    assert o1_partial.status is OrderStatus.PARTIALLY_FILLED
    assert book.peek_best(Side.BUY) == o1_partial
    assert book.get_order("o1") == o1_partial

    # Fully fill o1: removed and o2 becomes next
    o1_filled = book.reduce_order("o1", 3)
    assert o1_filled.remaining_quantity == 0
    assert o1_filled.status is OrderStatus.FILLED
    assert book.peek_best(Side.BUY) == o2

    # Fill o2: o3 becomes next
    book.reduce_order("o2", 8)
    assert book.peek_best(Side.BUY) == o3

    # Fill o3: book is now empty
    book.reduce_order("o3", 3)
    assert book.best_bid() is None
    assert book.peek_best(Side.BUY) is None


def test_cancel_front_middle_last_order_at_same_price() -> None:
    # Cancel middle, then front, then last
    book = OrderBook()
    o1 = _make_order("o1", Side.SELL, 10_500, 4, sequence=1)
    o2 = _make_order("o2", Side.SELL, 10_500, 6, sequence=2)
    o3 = _make_order("o3", Side.SELL, 10_500, 5, sequence=3)
    for o in (o1, o2, o3):
        book.add_order(o)

    # Cancel middle (o2)
    c2 = book.cancel_order("o2")
    assert c2.status is OrderStatus.CANCELLED
    assert book.get_depth() == BookDepth(bids=(), asks=((10_500, 9),))
    assert book.peek_best(Side.SELL) == o1

    # Cancel front (o1): lazy cleanup skips o1 and o2, exposing o3
    c1 = book.cancel_order("o1")
    assert c1.status is OrderStatus.CANCELLED
    assert book.get_depth() == BookDepth(bids=(), asks=((10_500, 5),))
    assert book.peek_best(Side.SELL) == o3

    # Cancel last (o3): price level disappears completely
    c3 = book.cancel_order("o3")
    assert c3.status is OrderStatus.CANCELLED
    assert book.best_ask() is None
    assert book.peek_best(Side.SELL) is None
    assert book.get_depth() == BookDepth(bids=(), asks=())


def test_cancel_middle_revealed_after_front_filled() -> None:
    book = OrderBook()
    o1 = _make_order("o1", Side.BUY, 10_000, 4, sequence=1)
    o2 = _make_order("o2", Side.BUY, 10_000, 6, sequence=2)
    o3 = _make_order("o3", Side.BUY, 10_000, 5, sequence=3)
    for o in (o1, o2, o3):
        book.add_order(o)

    book.cancel_order("o2")
    book.reduce_order("o1", 4)

    assert book.peek_best(Side.BUY) == o3
    assert book.get_depth() == BookDepth(bids=((10_000, 5),), asks=())


def test_price_level_reused_after_emptying() -> None:
    book = OrderBook()

    # Case 1: emptied by cancellation WITHOUT querying best_bid in between
    first = _make_order("b1", Side.BUY, 10_000, 5, sequence=1)
    book.add_order(first)
    book.cancel_order("b1")

    reused = _make_order("b2", Side.BUY, 10_000, 7, sequence=2)
    book.add_order(reused)
    assert book.best_bid() == 10_000
    assert book.peek_best(Side.BUY) == reused
    assert book.get_depth() == BookDepth(bids=((10_000, 7),), asks=())

    # Case 2: emptied by fill AND queried in between, then reused again
    book.reduce_order("b2", 7)
    assert book.best_bid() is None
    assert book.get_depth() == BookDepth(bids=(), asks=())

    reused_again = _make_order("b3", Side.BUY, 10_000, 9, sequence=3)
    book.add_order(reused_again)
    assert book.best_bid() == 10_000
    assert book.peek_best(Side.BUY) == reused_again
    assert book.get_depth() == BookDepth(bids=((10_000, 9),), asks=())


def test_depth_aggregation_ordering_and_level_limit() -> None:
    book = OrderBook()
    # Multiple bids across 4 price levels
    book.add_order(_make_order("b1", Side.BUY, 9_900, 10, sequence=1))
    book.add_order(_make_order("b2", Side.BUY, 10_100, 4, sequence=2))
    book.add_order(_make_order("b3", Side.BUY, 10_100, 6, sequence=3))
    book.add_order(_make_order("b4", Side.BUY, 10_200, 3, sequence=4))
    book.add_order(_make_order("b5", Side.BUY, 10_000, 8, sequence=5))

    # Multiple asks across 3 price levels, with middle level cancelled
    book.add_order(_make_order("a1", Side.SELL, 10_300, 5, sequence=6))
    book.add_order(_make_order("a2", Side.SELL, 10_400, 7, sequence=7))
    book.add_order(_make_order("a3", Side.SELL, 10_500, 9, sequence=8))
    book.cancel_order("a2")
    book.reduce_order("b2", 1)

    depth_all = book.get_depth(levels=5)
    assert depth_all.bids == ((10_200, 3), (10_100, 9), (10_000, 8), (9_900, 10))
    assert depth_all.asks == ((10_300, 5), (10_500, 9))

    depth_top2 = book.get_depth(levels=2)
    assert depth_top2.bids == ((10_200, 3), (10_100, 9))
    assert depth_top2.asks == ((10_300, 5), (10_500, 9))


def test_error_cases() -> None:
    book = OrderBook()
    o1 = _make_order("o1", Side.BUY, 10_000, 5, sequence=1)
    book.add_order(o1)

    # Duplicate order ID
    dup = _make_order("o1", Side.BUY, 10_000, 5, sequence=2)
    with pytest.raises(InvalidOrderError):
        book.add_order(dup)

    # Non-open orders rejected on add
    filled = _make_order(
        "o_filled",
        Side.BUY,
        10_000,
        5,
        sequence=3,
        remaining_quantity=0,
        status=OrderStatus.FILLED,
    )
    cancelled = _make_order(
        "o_canc",
        Side.SELL,
        10_500,
        5,
        sequence=4,
        remaining_quantity=5,
        status=OrderStatus.CANCELLED,
    )
    with pytest.raises(InvalidOrderError):
        book.add_order(filled)
    with pytest.raises(InvalidOrderError):
        book.add_order(cancelled)

    # Unknown IDs
    with pytest.raises(UnknownOrderError):
        book.get_order("nope")
    with pytest.raises(UnknownOrderError):
        book.cancel_order("nope")
    with pytest.raises(UnknownOrderError):
        book.reduce_order("nope", 1)

    # Cancel twice or reduce cancelled/filled
    book.cancel_order("o1")
    with pytest.raises(InvalidOrderError):
        book.cancel_order("o1")
    with pytest.raises(InvalidOrderError):
        book.reduce_order("o1", 1)

    # Invalid reduce quantities and depth levels
    o2 = _make_order("o2", Side.SELL, 10_200, 5, sequence=5)
    book.add_order(o2)
    with pytest.raises(InvalidOrderError):
        book.reduce_order("o2", 0)
    with pytest.raises(InvalidOrderError):
        book.reduce_order("o2", True)  # type: ignore[arg-type]
    with pytest.raises(InvalidOrderError):
        book.reduce_order("o2", 6)
    with pytest.raises(InvalidOrderError):
        book.get_depth(0)
    with pytest.raises(InvalidOrderError):
        book.get_depth(True)  # type: ignore[arg-type]
