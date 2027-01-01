"""Unit and integration tests for bots.exchange_client.ExchangeClient."""

from dataclasses import FrozenInstanceError
import threading
import pytest

from bots import (
    CancelAllResult,
    CancelResult,
    ExchangeClient,
    MarketSnapshot,
    OrderResult,
)
from exchange import BookDepth, Exchange, InvalidOrderError, OrderStatus, Side


def test_empty_and_one_sided_book_snapshots() -> None:
    ex = Exchange()
    client = ExchangeClient(ex, "bot")
    acct = client.register(cash_paise=100_000, shares=10)
    assert acct.cash_paise == 100_000
    assert acct.shares == 10

    snap = client.snapshot()
    assert isinstance(snap, MarketSnapshot)
    assert snap.best_bid_paise is None
    assert snap.best_ask_paise is None
    assert snap.mid_price_paise is None
    assert snap.spread_paise is None
    assert snap.depth == BookDepth(bids=(), asks=())
    assert snap.account == acct
    assert snap.open_orders == ()
    assert snap.last_trade_price_paise is None

    with pytest.raises(FrozenInstanceError):
        snap.mid_price_paise = 10_000.0  # type: ignore[misc]

    # One-sided book (only bid): mid_price and spread stay None
    bid_res = client.place_bid(10_000, 2)
    assert bid_res.ok is True
    snap_bid_only = client.snapshot()
    assert snap_bid_only.best_bid_paise == 10_000
    assert snap_bid_only.best_ask_paise is None
    assert snap_bid_only.mid_price_paise is None
    assert snap_bid_only.spread_paise is None


def test_quotes_resting_and_snapshot_fields() -> None:
    ex = Exchange()
    client = ExchangeClient(ex, "bot")
    client.register(cash_paise=200_000, shares=20)

    bid = client.place_bid(10_000, 4)
    ask = client.place_ask(10_300, 5)
    assert isinstance(bid, OrderResult) and bid.ok and bid.order is not None
    assert isinstance(ask, OrderResult) and ask.ok and ask.order is not None
    assert bid.order.status is OrderStatus.OPEN
    assert ask.order.status is OrderStatus.OPEN

    snap = client.snapshot()
    assert snap.best_bid_paise == 10_000
    assert snap.best_ask_paise == 10_300
    assert snap.mid_price_paise == 10_150.0
    assert snap.spread_paise == 300
    assert snap.depth == BookDepth(bids=((10_000, 4),), asks=((10_300, 5),))
    assert snap.account.reserved_cash_paise == 40_000
    assert snap.account.reserved_shares == 5
    assert snap.open_orders == (bid.order, ask.order)
    assert client.open_orders == (bid.order, ask.order)
    assert snap.last_trade_price_paise is None


def test_fills_arriving_maker_and_taker_and_drain() -> None:
    ex = Exchange()
    bot = ExchangeClient(ex, "bot")
    bot.register(cash_paise=200_000, shares=20)
    ex.register_trader("human", initial_cash_paise=200_000, initial_shares=20)

    # Maker fill: bot rests an ask, human crosses it
    ask_res = bot.place_ask(10_200, 5)
    assert ask_res.ok and ask_res.order is not None
    ex.submit_limit_order("human", Side.BUY, 10_200, 5, "h-1")

    maker_fills = bot.drain_fills()
    assert len(maker_fills) == 1
    assert maker_fills[0].role == "MAKER"
    assert maker_fills[0].side is Side.SELL
    assert maker_fills[0].price_paise == 10_200
    assert maker_fills[0].quantity == 5
    assert maker_fills[0].remaining_quantity == 0
    assert bot.drain_fills() == ()
    assert bot.open_orders == ()

    # Taker fill: human rests an ask, bot crosses it
    ex.submit_limit_order("human", Side.SELL, 10_100, 4, "h-2")
    bid_res = bot.place_bid(10_100, 4)
    assert bid_res.ok and bid_res.order is not None
    assert bid_res.order.status is OrderStatus.FILLED

    taker_fills = bot.drain_fills()
    assert len(taker_fills) == 1
    assert taker_fills[0].role == "TAKER"
    assert taker_fills[0].side is Side.BUY
    assert taker_fills[0].price_paise == 10_100
    assert taker_fills[0].quantity == 4
    assert bot.drain_fills() == ()

    snap = bot.snapshot()
    assert snap.last_trade_price_paise == 10_100
    assert snap.open_orders == ()


def test_rejected_orders_return_error_result_without_raising() -> None:
    ex = Exchange()
    bot = ExchangeClient(ex, "bot")
    bot.register(cash_paise=15_000, shares=3)

    # Insufficient cash
    bad_cash = bot.place_bid(10_000, 2)
    assert bad_cash.ok is False
    assert bad_cash.order is None
    assert bad_cash.error is not None and "InsufficientCashError" in bad_cash.error

    # Insufficient shares
    bad_shares = bot.place_ask(10_000, 4)
    assert bad_shares.ok is False
    assert bad_shares.order is None
    assert bad_shares.error is not None and "InsufficientSharesError" in bad_shares.error

    # Self-trade
    resting = bot.place_ask(10_000, 2)
    assert resting.ok and resting.order is not None
    self_trade = bot.place_bid(10_000, 1)
    assert self_trade.ok is False
    assert self_trade.order is None
    assert self_trade.error is not None and "SelfTradeError" in self_trade.error

    # Bad numeric parameters
    bad_price = bot.place_bid(0, 1)
    assert bad_price.ok is False
    assert bad_price.error is not None and "InvalidOrderError" in bad_price.error

    bad_qty = bot.place_ask(10_000, -1)
    assert bad_qty.ok is False
    assert bad_qty.error is not None and "InvalidOrderError" in bad_qty.error

    # Only the valid resting ask remains
    assert bot.open_orders == (resting.order,)


def test_cancel_and_cancel_all_including_filled_and_cancelled_orders() -> None:
    ex = Exchange()
    bot = ExchangeClient(ex, "bot")
    bot.register(cash_paise=200_000, shares=20)
    ex.register_trader("human", initial_cash_paise=200_000, initial_shares=20)

    # Place ask and let human fill it completely
    ask_res = bot.place_ask(10_000, 4)
    assert ask_res.order is not None
    ex.submit_limit_order("human", Side.BUY, 10_000, 4, "h-fill")

    # Cancelling a filled order never raises and reports cancelled_count == 0
    cancel_filled = bot.cancel(ask_res.order.order_id)
    assert isinstance(cancel_filled, CancelResult)
    assert cancel_filled.ok is True
    assert cancel_filled.cancelled_count == 0
    assert cancel_filled.order is not None
    assert cancel_filled.order.status is OrderStatus.FILLED
    assert cancel_filled.error is None

    # Place 2 open orders, cancel one, then cancel again (already cancelled)
    b1 = bot.place_bid(9_800, 2)
    b2 = bot.place_bid(9_900, 3)
    a1 = bot.place_ask(10_400, 2)
    assert b1.order and b2.order and a1.order

    c1 = bot.cancel(b1.order.order_id)
    assert c1.ok is True
    assert c1.cancelled_count == 1
    assert c1.order is not None and c1.order.status is OrderStatus.CANCELLED

    c1_again = bot.cancel(b1.order.order_id)
    assert c1_again.ok is True
    assert c1_again.cancelled_count == 0
    assert c1_again.order is not None and c1_again.order.status is OrderStatus.CANCELLED

    # Unknown / other-trader order returns ok=False without raising
    ex.register_trader("other", initial_cash_paise=50_000, initial_shares=0)
    other_order = ex.submit_limit_order("other", Side.BUY, 9_500, 1, "o-1")
    wrong_owner = bot.cancel(other_order.order_id)
    assert wrong_owner.ok is False
    assert wrong_owner.cancelled_count == 0
    assert wrong_owner.error is not None

    unknown = bot.cancel("ord-9999")
    assert unknown.ok is False
    assert unknown.cancelled_count == 0
    assert unknown.error is not None

    # cancel_all cancels the remaining 2 open orders
    all_res = bot.cancel_all()
    assert isinstance(all_res, CancelAllResult)
    assert all_res.ok is True
    assert all_res.attempted_count == 2
    assert all_res.cancelled_count == 2
    assert all_res.already_closed_count == 0
    assert all_res.failed_count == 0
    assert len(all_res.cancelled_orders) == 2
    assert bot.open_orders == ()
    assert bot.snapshot().open_orders == ()

    # cancel_all on empty open orders returns zeros cleanly
    empty_res = bot.cancel_all()
    assert empty_res.ok is True
    assert empty_res.attempted_count == 0
    assert empty_res.cancelled_count == 0


def test_resync_rebuilds_open_orders_from_exchange() -> None:
    ex = Exchange()
    bot = ExchangeClient(ex, "bot")
    bot.register(cash_paise=200_000, shares=20)

    r1 = bot.place_bid(9_900, 2)
    assert r1.order is not None

    # External mutation bypassing ExchangeClient
    ext_order = ex.submit_limit_order("bot", Side.SELL, 10_500, 3, "ext-1")
    ex.cancel_order("bot", r1.order.order_id)

    # Local cache is temporarily stale
    assert bot.open_orders == (r1.order,)

    synced = bot.resync()
    assert synced == (ext_order,)
    assert bot.open_orders == (ext_order,)
    assert bot.snapshot().open_orders == (ext_order,)


def test_unique_client_order_ids_across_calls_and_threads() -> None:
    ex = Exchange()
    bot = ExchangeClient(ex, "bot")
    bot.register(cash_paise=1_000_000, shares=500)

    generated_cids: list[str] = []
    cid_lock = threading.Lock()
    barrier = threading.Barrier(4)

    def worker(offset: int) -> None:
        barrier.wait(timeout=5)
        for i in range(15):
            if (offset + i) % 2 == 0:
                res = bot.place_bid(9_000 + i, 1)
            else:
                res = bot.place_ask(11_000 + i, 1)
            assert res.ok and res.order is not None
            with cid_lock:
                generated_cids.append(res.order.client_order_id)

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert len(generated_cids) == 60
    assert len(set(generated_cids)) == 60

    # A fresh ExchangeClient for the same trader also avoids collisions
    bot_restarted = ExchangeClient(ex, "bot")
    r_extra = bot_restarted.place_bid(8_500, 1)
    assert r_extra.ok and r_extra.order is not None
    assert r_extra.order.client_order_id not in generated_cids


def test_constructor_validation() -> None:
    ex = Exchange()
    with pytest.raises(InvalidOrderError):
        ExchangeClient("not-an-exchange", "bot")  # type: ignore[arg-type]
    with pytest.raises(InvalidOrderError):
        ExchangeClient(ex, "")
    with pytest.raises(InvalidOrderError):
        ExchangeClient(ex, "   ")
