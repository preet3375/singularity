"""Unit and randomized invariant tests for Phase 1, Part 1.4 MatchingEngine."""

import random
import pytest

from exchange import (
    Account,
    BookDepth,
    ExchangeError,
    MatchingEngine,
    Order,
    OrderBook,
    OrderStatus,
    SelfTradeError,
    Side,
    release_for_order,
    reserve_for_order,
)


def _submit(
    book: OrderBook,
    engine: MatchingEngine,
    accounts: dict[str, Account],
    trader_id: str,
    side: Side,
    price_paise: int,
    quantity: int,
    seq: int,
):
    """Reserve funds, construct an OPEN Order, and run MatchingEngine.match."""
    prev = accounts[trader_id]
    accounts[trader_id] = reserve_for_order(prev, side, price_paise, quantity)
    order = Order(
        order_id=f"ord-{seq}",
        client_order_id=f"cid-{seq}",
        trader_id=trader_id,
        side=side,
        price_paise=price_paise,
        quantity=quantity,
        remaining_quantity=quantity,
        status=OrderStatus.OPEN,
        sequence=seq,
    )
    try:
        return engine.match(order, accounts)
    except ExchangeError:
        accounts[trader_id] = prev
        raise


def _assert_invariants(
    book: OrderBook,
    accounts: dict[str, Account],
    initial_cash: int,
    initial_shares: int,
) -> None:
    total_cash = sum(a.cash_paise for a in accounts.values())
    total_shares = sum(a.shares for a in accounts.values())
    assert total_cash == initial_cash
    assert total_shares == initial_shares

    open_orders = book.all_open_orders()
    for tid, acct in accounts.items():
        expected_reserved_cash = sum(
            o.price_paise * o.remaining_quantity
            for o in open_orders
            if o.trader_id == tid and o.side is Side.BUY
        )
        expected_reserved_shares = sum(
            o.remaining_quantity
            for o in open_orders
            if o.trader_id == tid and o.side is Side.SELL
        )
        assert acct.reserved_cash_paise == expected_reserved_cash
        assert acct.reserved_shares == expected_reserved_shares
        assert 0 <= acct.reserved_cash_paise <= acct.cash_paise
        assert 0 <= acct.reserved_shares <= acct.shares

    best_bid, best_ask = book.best_bid_ask()
    if best_bid is not None and best_ask is not None:
        assert best_bid < best_ask


def test_full_fill() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=100_000, shares=0),
        "bob": Account("bob", cash_paise=50_000, shares=10),
    }

    res1 = _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 5, seq=1)
    assert res1.trades == ()
    assert res1.order.status is OrderStatus.OPEN

    res2 = _submit(book, engine, accounts, "alice", Side.BUY, 10_000, 5, seq=2)
    assert len(res2.trades) == 1
    trd = res2.trades[0]
    assert trd.price_paise == 10_000
    assert trd.quantity == 5
    assert trd.buyer_id == "alice"
    assert trd.seller_id == "bob"
    assert res2.order.status is OrderStatus.FILLED
    assert res2.order.remaining_quantity == 0
    assert book.best_bid_ask() == (None, None)
    assert accounts["alice"] == Account("alice", cash_paise=50_000, shares=5)
    assert accounts["bob"] == Account("bob", cash_paise=100_000, shares=5)
    _assert_invariants(book, accounts, 150_000, 10)


def test_partial_fill_leaves_remainder_on_book() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=200_000, shares=0),
        "bob": Account("bob", cash_paise=0, shares=10),
    }

    _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 4, seq=1)
    res = _submit(book, engine, accounts, "alice", Side.BUY, 10_000, 10, seq=2)

    assert len(res.trades) == 1
    assert res.trades[0].quantity == 4
    assert res.order.status is OrderStatus.PARTIALLY_FILLED
    assert res.order.remaining_quantity == 6
    assert book.best_bid_ask() == (10_000, None)
    assert book.get_depth() == BookDepth(bids=((10_000, 6),), asks=())
    assert accounts["alice"].reserved_cash_paise == 60_000
    assert accounts["alice"].cash_paise == 160_000
    assert accounts["alice"].shares == 4
    _assert_invariants(book, accounts, 200_000, 10)


def test_multi_level_match_and_price_improvement() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=200_000, shares=0),
        "bob": Account("bob", cash_paise=0, shares=10),
        "carol": Account("carol", cash_paise=0, shares=10),
    }

    # Resting asks at 10_000 (3 shares) and 10_200 (4 shares) and 10_600 (5 shares)
    _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 3, seq=1)
    _submit(book, engine, accounts, "carol", Side.SELL, 10_200, 4, seq=2)
    _submit(book, engine, accounts, "bob", Side.SELL, 10_600, 5, seq=3)

    # Alice buys 10 shares at limit 10_500: fills 3 @ 10_000 and 4 @ 10_200; 3 rest @ 10_500
    res = _submit(book, engine, accounts, "alice", Side.BUY, 10_500, 10, seq=4)
    assert len(res.trades) == 2
    assert (res.trades[0].price_paise, res.trades[0].quantity) == (10_000, 3)
    assert (res.trades[1].price_paise, res.trades[1].quantity) == (10_200, 4)
    assert res.order.status is OrderStatus.PARTIALLY_FILLED
    assert res.order.remaining_quantity == 3

    # Paid 30_000 + 40_800 = 70_800 (saved 500*3 + 300*4 = 2_700 vs limit).
    # Remaining reserved cash backs the 3 resting shares @ 10_500 = 31_500.
    assert accounts["alice"].cash_paise == 200_000 - 70_800
    assert accounts["alice"].reserved_cash_paise == 31_500
    assert accounts["alice"].available_cash_paise == 200_000 - 70_800 - 31_500
    assert book.best_bid_ask() == (10_500, 10_600)
    _assert_invariants(book, accounts, 200_000, 20)


def test_same_price_time_priority_ties() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=100_000, shares=0),
        "bob": Account("bob", cash_paise=0, shares=10),
        "carol": Account("carol", cash_paise=0, shares=10),
    }

    _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 4, seq=1)
    _submit(book, engine, accounts, "carol", Side.SELL, 10_000, 4, seq=2)

    res = _submit(book, engine, accounts, "alice", Side.BUY, 10_000, 5, seq=3)
    assert len(res.trades) == 2
    assert res.trades[0].seller_id == "bob"
    assert res.trades[0].quantity == 4
    assert res.trades[1].seller_id == "carol"
    assert res.trades[1].quantity == 1
    assert book.get_order("ord-2").remaining_quantity == 3
    _assert_invariants(book, accounts, 100_000, 20)


def test_sell_incoming_price_improvement() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=100_000, shares=0),
        "bob": Account("bob", cash_paise=0, shares=10),
    }

    # Resting BUY at 10_500; incoming SELL at 10_000 trades at resting 10_500
    _submit(book, engine, accounts, "alice", Side.BUY, 10_500, 4, seq=1)
    res = _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 4, seq=2)
    assert len(res.trades) == 1
    assert res.trades[0].price_paise == 10_500
    assert accounts["bob"].cash_paise == 42_000
    assert accounts["alice"].cash_paise == 58_000
    assert accounts["alice"].reserved_cash_paise == 0
    _assert_invariants(book, accounts, 100_000, 10)


def test_cancelled_orders_skipped_during_matching() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=100_000, shares=0),
        "bob": Account("bob", cash_paise=0, shares=10),
        "carol": Account("carol", cash_paise=0, shares=10),
    }

    _submit(book, engine, accounts, "bob", Side.SELL, 9_900, 5, seq=1)
    _submit(book, engine, accounts, "carol", Side.SELL, 10_100, 5, seq=2)

    cancelled = book.cancel_order("ord-1")
    accounts["bob"] = release_for_order(accounts["bob"], cancelled)

    # Incoming BUY @ 10_200 must skip cancelled 9_900 and trade against carol @ 10_100
    res = _submit(book, engine, accounts, "alice", Side.BUY, 10_200, 5, seq=3)
    assert len(res.trades) == 1
    assert res.trades[0].seller_id == "carol"
    assert res.trades[0].price_paise == 10_100
    _assert_invariants(book, accounts, 100_000, 20)


def test_self_trade_rejects_whole_order_without_any_state_change() -> None:
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts = {
        "alice": Account("alice", cash_paise=200_000, shares=10),
        "bob": Account("bob", cash_paise=50_000, shares=10),
    }

    # Bob offers 3 @ 10_000; Alice ALSO offers 4 @ 10_200.
    _submit(book, engine, accounts, "bob", Side.SELL, 10_000, 3, seq=1)
    _submit(book, engine, accounts, "alice", Side.SELL, 10_200, 4, seq=2)

    snapshot_accounts = dict(accounts)
    snapshot_depth = book.get_depth()

    # Alice buys 5 @ 10_300 -> would fill Bob (3) and then reach Alice (2)!
    # Must reject the ENTIRE order BEFORE filling Bob or changing any state.
    with pytest.raises(SelfTradeError):
        _submit(book, engine, accounts, "alice", Side.BUY, 10_300, 5, seq=3)

    assert accounts == snapshot_accounts
    assert book.get_depth() == snapshot_depth
    assert book.get_order("ord-1").remaining_quantity == 3
    assert book.get_order("ord-2").remaining_quantity == 4
    assert not book.has_order("ord-3")

    # Buying only 3 @ 10_300 fills Bob cleanly without reaching Alice's order
    res = _submit(book, engine, accounts, "alice", Side.BUY, 10_300, 3, seq=4)
    assert len(res.trades) == 1
    assert res.trades[0].seller_id == "bob"
    assert res.order.status is OrderStatus.FILLED
    _assert_invariants(book, accounts, 250_000, 20)


def test_seeded_random_invariants() -> None:
    rng = random.Random(42)
    book = OrderBook()
    engine = MatchingEngine(book)

    accounts = {
        f"t{i}": Account(f"t{i}", cash_paise=500_000, shares=50)
        for i in range(4)
    }
    initial_cash = sum(a.cash_paise for a in accounts.values())
    initial_shares = sum(a.shares for a in accounts.values())

    seq = 1
    for _ in range(300):
        # Occasionally cancel a random open order
        open_orders = book.all_open_orders()
        if open_orders and rng.random() < 0.2:
            victim = rng.choice(open_orders)
            cancelled = book.cancel_order(victim.order_id)
            accounts[victim.trader_id] = release_for_order(
                accounts[victim.trader_id], cancelled
            )
            _assert_invariants(book, accounts, initial_cash, initial_shares)
            continue

        trader_id = f"t{rng.randrange(4)}"
        side = rng.choice([Side.BUY, Side.SELL])
        price = rng.randint(95, 105) * 100
        qty = rng.randint(1, 8)

        try:
            _submit(book, engine, accounts, trader_id, side, price, qty, seq)
            seq += 1
        except ExchangeError:
            # Insufficient funds/shares or self-trade: invariants must still hold
            pass

        _assert_invariants(book, accounts, initial_cash, initial_shares)
