"""Integration, randomized invariant, concurrency, and edge-case tests for Exchange.

All tests exercise the exchange strictly through the public Exchange interface.
"""

from collections import defaultdict
import random
import threading
import pytest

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
    UnknownOrderError,
    UnknownTraderError,
)


def _assert_exchange_invariants(
    ex: Exchange,
    traders: list[str],
    initial_cash: int,
    initial_shares: int,
    known_orders: dict[str, Order],
) -> None:
    """Verify conservation, balance, reservation, book, and trade invariants."""
    accounts = {tid: ex.get_account(tid) for tid in traders}

    # 1. Total cash and shares unchanged; no negative or over-reserved balances.
    assert sum(a.cash_paise for a in accounts.values()) == initial_cash
    assert sum(a.shares for a in accounts.values()) == initial_shares
    for acct in accounts.values():
        assert acct.cash_paise >= 0
        assert acct.reserved_cash_paise >= 0
        assert acct.available_cash_paise >= 0
        assert acct.reserved_cash_paise <= acct.cash_paise
        assert acct.shares >= 0
        assert acct.reserved_shares >= 0
        assert acct.available_shares >= 0
        assert acct.reserved_shares <= acct.shares

    # 2. Reservations match open orders, and open orders match book depth.
    expected_bid_levels: dict[int, int] = defaultdict(int)
    expected_ask_levels: dict[int, int] = defaultdict(int)
    for tid in traders:
        open_orders = ex.get_open_orders(tid)
        for order in open_orders:
            assert order.status in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)
            assert order.remaining_quantity > 0
            if order.side is Side.BUY:
                expected_bid_levels[order.price_paise] += order.remaining_quantity
            else:
                expected_ask_levels[order.price_paise] += order.remaining_quantity

        expected_res_cash = sum(
            o.price_paise * o.remaining_quantity
            for o in open_orders
            if o.side is Side.BUY
        )
        expected_res_shares = sum(
            o.remaining_quantity for o in open_orders if o.side is Side.SELL
        )
        assert accounts[tid].reserved_cash_paise == expected_res_cash
        assert accounts[tid].reserved_shares == expected_res_shares

    depth = ex.get_depth(levels=10_000)
    expected_bids = tuple(sorted(expected_bid_levels.items(), reverse=True))
    expected_asks = tuple(sorted(expected_ask_levels.items()))
    assert depth == BookDepth(bids=expected_bids, asks=expected_asks)

    # 3. Book is not crossed, and top of book matches depth.
    best_bid, best_ask = ex.get_best_bid_ask()
    assert best_bid == (depth.bids[0][0] if depth.bids else None)
    assert best_ask == (depth.asks[0][0] if depth.asks else None)
    if best_bid is not None and best_ask is not None:
        assert best_bid < best_ask

    # 4. Filled quantities match recorded trades across all known orders.
    trades = ex.get_trades()
    traded_qty_by_order: dict[str, int] = defaultdict(int)
    prev_seq = 0
    for trd in trades:
        assert trd.buyer_id != trd.seller_id
        assert trd.buy_order_id != trd.sell_order_id
        assert trd.price_paise > 0
        assert trd.quantity > 0
        assert trd.sequence > prev_seq
        prev_seq = trd.sequence
        traded_qty_by_order[trd.buy_order_id] += trd.quantity
        traded_qty_by_order[trd.sell_order_id] += trd.quantity

    for order_id in known_orders:
        latest = ex.get_order(order_id)
        known_orders[order_id] = latest
        assert latest.filled_quantity == traded_qty_by_order.get(order_id, 0)


def test_immediately_filled_order_get_idempotent_retry_and_cancel() -> None:
    """An order that fills completely on arrival must stay queryable and idempotent."""
    ex = Exchange()
    ex.register_trader("alice", 100_000, 0)
    ex.register_trader("bob", 0, 10)

    ex.submit_limit_order("bob", Side.SELL, 10_000, 5, "b-1")
    taker = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1")
    assert taker.status is OrderStatus.FILLED
    assert taker.remaining_quantity == 0

    # Must be retrievable via get_order
    assert ex.get_order(taker.order_id) == taker

    # Idempotent retry must return the same FILLED order without creating a duplicate
    retried = ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1")
    assert retried == taker
    assert len(ex.get_trades()) == 1

    # Conflicting reuse of the same client_order_id must still be rejected
    with pytest.raises(InvalidOrderError):
        ex.submit_limit_order("alice", Side.BUY, 10_100, 5, "a-1")

    # Cancelling an already-filled taker order must raise InvalidOrderError (not UnknownOrderError)
    with pytest.raises(InvalidOrderError):
        ex.cancel_order("alice", taker.order_id)
    with pytest.raises(InvalidOrderError):
        ex.cancel_order("bob", taker.order_id)

    # Idempotent retry still works even when trader now has zero available cash
    assert ex.get_account("alice").available_cash_paise == 50_000
    ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-2")
    assert ex.get_account("alice").available_cash_paise == 0
    assert ex.submit_limit_order("alice", Side.BUY, 10_000, 5, "a-1") == taker


def test_seeded_random_thousands_of_submits_and_cancels() -> None:
    """Run 2,500 seeded random operations and check every invariant after every step."""
    rng = random.Random(20261217)
    ex = Exchange()
    traders = [f"trader_{i}" for i in range(6)]
    for tid in traders:
        ex.register_trader(tid, initial_cash_paise=1_000_000, initial_shares=100)

    initial_cash = 6 * 1_000_000
    initial_shares = 6 * 100
    known_orders: dict[str, Order] = {}
    accepted_specs: list[tuple[str, Side, int, int, str]] = []

    for step in range(2_500):
        roll = rng.random()

        if roll < 0.25 and known_orders:
            # Prefer cancelling an open order, occasionally try cancelling a closed one
            all_open = [o for tid in traders for o in ex.get_open_orders(tid)]
            if all_open and rng.random() < 0.85:
                target = rng.choice(all_open)
                cancelled = ex.cancel_order(target.trader_id, target.order_id)
                assert cancelled.status is OrderStatus.CANCELLED
                known_orders[cancelled.order_id] = cancelled
            else:
                target = rng.choice(list(known_orders.values()))
                try:
                    cancelled = ex.cancel_order(target.trader_id, target.order_id)
                    known_orders[cancelled.order_id] = cancelled
                except InvalidOrderError:
                    pass
        elif roll < 0.30 and accepted_specs:
            # Exact idempotent retry must return the current snapshot without mutating
            tid, side, price, qty, cid = rng.choice(accepted_specs)
            retried = ex.submit_limit_order(tid, side, price, qty, cid)
            assert retried.order_id == ex.get_order(retried.order_id).order_id
        else:
            tid = rng.choice(traders)
            side = rng.choice([Side.BUY, Side.SELL])
            price = rng.randint(95, 106) * 100
            qty = rng.randint(1, 10)
            cid = f"cid-{step}"
            try:
                order = ex.submit_limit_order(tid, side, price, qty, cid)
                known_orders[order.order_id] = order
                accepted_specs.append((tid, side, price, qty, cid))
            except (InsufficientCashError, InsufficientSharesError, SelfTradeError):
                pass

        _assert_exchange_invariants(
            ex, traders, initial_cash, initial_shares, known_orders
        )

    # Confirm unread fills match executed trades in total volume
    trades = ex.get_trades()
    assert len(trades) > 100
    total_traded_shares = sum(t.quantity for t in trades)
    all_polled_fills = [f for tid in traders for f in ex.poll_fills(tid)]
    assert sum(f.quantity for f in all_polled_fills if f.role == "MAKER") == total_traded_shares
    assert sum(f.quantity for f in all_polled_fills if f.role == "TAKER") == total_traded_shares


def test_concurrent_submits_and_cancels_preserve_invariants() -> None:
    """Hammer Exchange concurrently from 8 threads submitting, retrying, and cancelling."""
    ex = Exchange()
    num_traders = 8
    traders = [f"bot_{i}" for i in range(num_traders)]
    for tid in traders:
        ex.register_trader(tid, initial_cash_paise=1_000_000, initial_shares=100)

    initial_cash = num_traders * 1_000_000
    initial_shares = num_traders * 100

    barrier = threading.Barrier(num_traders)
    errors: list[BaseException] = []
    submitted_ids_lock = threading.Lock()
    known_orders: dict[str, Order] = {}

    # Include both a reading callback and a crashing callback during concurrent load
    ex.subscribe_fills(traders[0], lambda _f: ex.get_best_bid_ask())
    ex.subscribe_fills(traders[1], lambda _f: (_ for _ in ()).throw(RuntimeError("boom")))

    def worker(idx: int) -> None:
        tid = traders[idx]
        rng = random.Random(10_000 + idx)
        local_specs: list[tuple[Side, int, int, str]] = []
        try:
            barrier.wait(timeout=5)
            for step in range(250):
                action = rng.random()
                if action < 0.25:
                    open_orders = ex.get_open_orders(tid)
                    if open_orders:
                        victim = rng.choice(open_orders)
                        try:
                            ex.cancel_order(tid, victim.order_id)
                        except InvalidOrderError:
                            pass
                elif action < 0.35 and local_specs:
                    side, price, qty, cid = rng.choice(local_specs)
                    ex.submit_limit_order(tid, side, price, qty, cid)
                elif action < 0.45:
                    ex.get_best_bid_ask()
                    ex.get_depth(levels=5)
                    ex.get_account(tid)
                    ex.get_trades(limit=10)
                else:
                    side = rng.choice([Side.BUY, Side.SELL])
                    price = rng.randint(98, 103) * 100
                    qty = rng.randint(1, 6)
                    cid = f"{tid}-{step}"
                    try:
                        order = ex.submit_limit_order(tid, side, price, qty, cid)
                        local_specs.append((side, price, qty, cid))
                        with submitted_ids_lock:
                            known_orders[order.order_id] = order
                    except (InsufficientCashError, InsufficientSharesError, SelfTradeError):
                        pass
        except BaseException as exc:  # pragma: no cover - captured for assertion
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_traders)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)
        assert not t.is_alive()

    assert not errors
    _assert_exchange_invariants(ex, traders, initial_cash, initial_shares, known_orders)


def test_cancel_racing_a_fill() -> None:
    """Race cancel_order against a crossing fill using a barrier across 40 rounds."""
    ex = Exchange()
    ex.register_trader("maker", initial_cash_paise=0, initial_shares=400)
    ex.register_trader("taker", initial_cash_paise=4_000_000, initial_shares=0)
    traders = ["maker", "taker"]
    known_orders: dict[str, Order] = {}

    cancel_wins = 0
    fill_wins = 0

    for round_idx in range(40):
        resting = ex.submit_limit_order("maker", Side.SELL, 10_000, 10, f"m-{round_idx}")
        known_orders[resting.order_id] = resting
        trades_before = len(ex.get_trades())

        barrier = threading.Barrier(2)
        cancel_outcome: list[object] = []
        fill_outcome: list[object] = []

        def do_cancel() -> None:
            barrier.wait(timeout=5)
            try:
                cancel_outcome.append(ex.cancel_order("maker", resting.order_id))
            except ExchangeError as exc:
                cancel_outcome.append(exc)

        def do_fill() -> None:
            barrier.wait(timeout=5)
            try:
                fill_outcome.append(
                    ex.submit_limit_order("taker", Side.BUY, 10_000, 10, f"t-{round_idx}")
                )
            except ExchangeError as exc:
                fill_outcome.append(exc)

        t_cancel = threading.Thread(target=do_cancel)
        t_fill = threading.Thread(target=do_fill)
        t_cancel.start()
        t_fill.start()
        t_cancel.join(timeout=5)
        t_fill.join(timeout=5)

        taker_order = fill_outcome[0]
        assert isinstance(taker_order, Order)
        known_orders[taker_order.order_id] = taker_order

        trades_after = len(ex.get_trades())
        if isinstance(cancel_outcome[0], Order):
            # Cancel won the race: resting cancelled, taker rests OPEN, no trade
            cancel_wins += 1
            assert cancel_outcome[0].status is OrderStatus.CANCELLED
            assert taker_order.status is OrderStatus.OPEN
            assert trades_after == trades_before
            # Clean up taker's resting bid before next round
            cancelled_taker = ex.cancel_order("taker", taker_order.order_id)
            known_orders[cancelled_taker.order_id] = cancelled_taker
        else:
            # Fill won the race: trade executed, cancel rejected as already filled
            fill_wins += 1
            assert isinstance(cancel_outcome[0], InvalidOrderError)
            assert taker_order.status is OrderStatus.FILLED
            assert trades_after == trades_before + 1

        _assert_exchange_invariants(ex, traders, 4_000_000, 400, known_orders)

    assert cancel_wins + fill_wins == 40


def test_cancel_racing_a_partial_fill() -> None:
    """Race cancel_order against a partial fill and verify exact remainder release."""
    ex = Exchange()
    ex.register_trader("maker", initial_cash_paise=0, initial_shares=200)
    ex.register_trader("taker", initial_cash_paise=2_000_000, initial_shares=0)
    traders = ["maker", "taker"]
    known_orders: dict[str, Order] = {}

    for round_idx in range(20):
        resting = ex.submit_limit_order("maker", Side.SELL, 10_000, 10, f"pm-{round_idx}")
        known_orders[resting.order_id] = resting
        trades_before = len(ex.get_trades())

        barrier = threading.Barrier(2)
        cancel_outcome: list[object] = []
        fill_outcome: list[object] = []

        def do_cancel() -> None:
            barrier.wait(timeout=5)
            cancel_outcome.append(ex.cancel_order("maker", resting.order_id))

        def do_partial_fill() -> None:
            barrier.wait(timeout=5)
            fill_outcome.append(
                ex.submit_limit_order("taker", Side.BUY, 10_000, 4, f"pt-{round_idx}")
            )

        t_cancel = threading.Thread(target=do_cancel)
        t_fill = threading.Thread(target=do_partial_fill)
        t_cancel.start()
        t_fill.start()
        t_cancel.join(timeout=5)
        t_fill.join(timeout=5)

        cancelled = cancel_outcome[0]
        taker_order = fill_outcome[0]
        assert isinstance(cancelled, Order)
        assert isinstance(taker_order, Order)
        assert cancelled.status is OrderStatus.CANCELLED
        known_orders[cancelled.order_id] = cancelled
        known_orders[taker_order.order_id] = taker_order

        if len(ex.get_trades()) == trades_before:
            # Cancel ran first: all 10 shares cancelled, taker's 4-share bid rests OPEN
            assert cancelled.remaining_quantity == 10
            assert taker_order.status is OrderStatus.OPEN
            c_taker = ex.cancel_order("taker", taker_order.order_id)
            known_orders[c_taker.order_id] = c_taker
        else:
            # Partial fill ran first: 4 shares traded, remaining 6 shares cancelled
            assert len(ex.get_trades()) == trades_before + 1
            assert cancelled.remaining_quantity == 6
            assert taker_order.status is OrderStatus.FILLED

        _assert_exchange_invariants(ex, traders, 2_000_000, 200, known_orders)


def test_bad_inputs_across_public_methods() -> None:
    """Reject malformed arguments on every Exchange method without mutating state."""
    for bad_symbol in ("", "   ", None, 123):
        with pytest.raises(InvalidOrderError):
            Exchange(symbol=bad_symbol)  # type: ignore[arg-type]

    ex = Exchange()
    ex.register_trader("alice", 50_000, 5)
    resting = ex.submit_limit_order("alice", Side.SELL, 10_000, 2, "a-1")

    # Bad register_trader inputs
    for bad_tid in ("", "   ", None, 42, "alice"):
        with pytest.raises(InvalidOrderError):
            ex.register_trader(bad_tid, 1_000, 0)  # type: ignore[arg-type]
    for bad_num in (True, False, 10.5, "100", None):
        with pytest.raises(InvalidOrderError):
            ex.register_trader("bob", bad_num, 0)  # type: ignore[arg-type]
        with pytest.raises(InvalidOrderError):
            ex.register_trader("bob", 1_000, bad_num)  # type: ignore[arg-type]
    with pytest.raises(InsufficientCashError):
        ex.register_trader("bob", -1, 0)
    with pytest.raises(InsufficientSharesError):
        ex.register_trader("bob", 0, -1)

    # Bad submit_limit_order inputs
    for unknown_tid in ("nobody", "", None, 123):
        with pytest.raises(UnknownTraderError):
            ex.submit_limit_order(unknown_tid, Side.BUY, 10_000, 1, "c-1")  # type: ignore[arg-type]
    for bad_side in ("BUY", "SELL", None, 1):
        with pytest.raises(InvalidOrderError):
            ex.submit_limit_order("alice", bad_side, 10_000, 1, "c-1")  # type: ignore[arg-type]
    for bad_int in (
        0,
        -100,
        10.5,
        float("inf"),
        float("nan"),
        True,
        False,
        "100",
        None,
    ):
        with pytest.raises(InvalidOrderError):
            ex.submit_limit_order("alice", Side.BUY, bad_int, 1, "c-1")  # type: ignore[arg-type]
        with pytest.raises(InvalidOrderError):
            ex.submit_limit_order("alice", Side.BUY, 10_000, bad_int, "c-1")  # type: ignore[arg-type]
    for bad_cid in ("", "   ", None, 99):
        with pytest.raises(InvalidOrderError):
            ex.submit_limit_order("alice", Side.BUY, 10_000, 1, bad_cid)  # type: ignore[arg-type]

    # Bad cancel_order / get_order / query inputs
    for unknown_tid in ("nobody", "", None, 123):
        with pytest.raises(UnknownTraderError):
            ex.cancel_order(unknown_tid, resting.order_id)  # type: ignore[arg-type]
        with pytest.raises(UnknownTraderError):
            ex.get_open_orders(unknown_tid)  # type: ignore[arg-type]
        with pytest.raises(UnknownTraderError):
            ex.get_account(unknown_tid)  # type: ignore[arg-type]
        with pytest.raises(UnknownTraderError):
            ex.poll_fills(unknown_tid)  # type: ignore[arg-type]
        with pytest.raises(UnknownTraderError):
            ex.subscribe_fills(unknown_tid, lambda _f: None)  # type: ignore[arg-type]

    for bad_oid in ("ord-999", "", None, 123):
        with pytest.raises(UnknownOrderError):
            ex.cancel_order("alice", bad_oid)  # type: ignore[arg-type]
        with pytest.raises(UnknownOrderError):
            ex.get_order(bad_oid)  # type: ignore[arg-type]

    for bad_limit in (0, -1, True, False, 1.5, float("nan"), "5"):
        with pytest.raises(InvalidOrderError):
            ex.get_depth(levels=bad_limit)  # type: ignore[arg-type]
        with pytest.raises(InvalidOrderError):
            ex.get_trades(limit=bad_limit)  # type: ignore[arg-type]
    with pytest.raises(InvalidOrderError):
        ex.get_depth(levels=None)  # type: ignore[arg-type]

    for bad_cb in (None, 123, "callback"):
        with pytest.raises(InvalidOrderError):
            ex.subscribe_fills("alice", bad_cb)  # type: ignore[arg-type]

    # State remained completely untouched by all bad calls
    assert ex.get_account("alice") == Account(
        "alice", cash_paise=50_000, shares=5, reserved_shares=2
    )
    assert ex.get_open_orders("alice") == (resting,)
    assert ex.get_trades() == ()


def test_failing_and_reentrant_callbacks() -> None:
    """Failing callbacks stay isolated; re-entrant callbacks can read, submit, cancel, and subscribe."""
    ex = Exchange()
    ex.register_trader("alice", 200_000, 0)
    ex.register_trader("bob", 100_000, 10)
    ex.register_trader("carol", 100_000, 10)

    bob_second_cb_fills: list[Fill] = []
    bob_late_cb_fills: list[Fill] = []
    carol_fills: list[Fill] = []
    alice_fills: list[Fill] = []

    def bad_arity_cb() -> None:  # pragma: no cover - signature mismatch tested at runtime
        pass

    def crashing_bob_cb(_fill: Fill) -> None:
        raise ValueError("boom")

    def reentrant_bob_cb(fill: Fill) -> None:
        bob_second_cb_fills.append(fill)
        if fill.client_order_id == "b-1":
            # Read-only queries, subscribe a new callback, cancel an open order,
            # attempt an invalid order (catching error), and submit a new matching order.
            assert ex.get_order(fill.order_id).status is OrderStatus.FILLED
            assert ex.get_account("bob").cash_paise == 130_000
            ex.subscribe_fills("bob", bob_late_cb_fills.append)
            ex.cancel_order("bob", bob_extra_ask.order_id)

            with pytest.raises(InsufficientSharesError):
                ex.submit_limit_order("bob", Side.SELL, 10_000, 999, "b-too-big")

            # Re-entrant order hits Carol's resting bid and triggers Carol's callback too
            ex.submit_limit_order("bob", Side.SELL, 9_800, 2, "b-reenter")

    ex.subscribe_fills("bob", bad_arity_cb)  # type: ignore[arg-type]
    ex.subscribe_fills("bob", crashing_bob_cb)
    ex.subscribe_fills("bob", reentrant_bob_cb)
    ex.subscribe_fills("carol", carol_fills.append)
    ex.subscribe_fills("alice", alice_fills.append)

    ex.submit_limit_order("carol", Side.BUY, 9_800, 2, "c-1")
    ex.submit_limit_order("bob", Side.SELL, 10_000, 3, "b-1")
    bob_extra_ask = ex.submit_limit_order("bob", Side.SELL, 10_500, 4, "b-extra")

    # Alice buys 3 @ 10_000 -> matches Bob's b-1 -> Bob's callback runs, cancels b-extra,
    # subscribes bob_late_cb_fills (not yet invoked for b-1), and sells 2 @ 9_800 to Carol.
    alice_order = ex.submit_limit_order("alice", Side.BUY, 10_000, 3, "a-1")
    assert alice_order.status is OrderStatus.FILLED
    assert ex.get_order(bob_extra_ask.order_id).status is OrderStatus.CANCELLED
    assert len(alice_fills) == 1
    assert len(carol_fills) == 1
    assert [f.client_order_id for f in bob_second_cb_fills] == ["b-1", "b-reenter"]
    # Late-subscribed callback missed b-1 but received b-reenter
    assert [f.client_order_id for f in bob_late_cb_fills] == ["b-reenter"]

    known = {
        alice_order.order_id: alice_order,
        bob_extra_ask.order_id: ex.get_order(bob_extra_ask.order_id),
    }
    _assert_exchange_invariants(
        ex,
        ["alice", "bob", "carol"],
        initial_cash=400_000,
        initial_shares=20,
        known_orders=known,
    )
