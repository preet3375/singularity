"""Guide fixtures and funded exchange checks, including per-event accounting."""
from concurrent.futures import ThreadPoolExecutor
from random import Random

import pytest

from exchange import (Exchange, Side, OrderStatus, InvalidOrderError, SelfTradeError,
                      InsufficientCashError, InsufficientSharesError)
from exchange.guide02.book import HERE, replay


@pytest.mark.parametrize("case", ["", "empty", "no_cross", "fifo", "levels", "cancel", "sweep", "my_test"])
def test_exact(case):
    folder = HERE / "tests" / case if case else HERE
    rows = (folder / "orders.txt").read_text().splitlines()
    lines = list(replay(rows))
    assert lines == (folder / "expected.txt").read_text().splitlines()
    assert lines == list(replay(rows))
    if not case:
        assert lines == (HERE / "actual.txt").read_text().splitlines()
        fills = [list(map(int, line.split()[-2:])) for line in lines if line.startswith("FILL")]
        assert len(fills) == 5 and sum(q for p, q in fills) == 17
        assert sum(p*q for p, q in fills) == 1707


def test_boundary_fifo_cancel_and_reuse():
    rows = """L a S 10 2
L b S 10 2
L c S 10 3
X b
M d B 0 3
X c
X c
L e S 11 1
L f S 12 2
L g S 13 1
L h B 12 6
L a B 9 1
M h S 0 2
M d S 0 1
L b B 7 1"""
    assert list(replay(rows.splitlines())) == [
        "REST a 10 2", "REST b 10 2", "REST c 10 3", "CANCEL b 2",
        "FILL d a 10 2", "FILL d c 10 1", "CANCEL c 2", "REJECT c",
        "REST e 11 1", "REST f 12 2", "REST g 13 1", "FILL h e 11 1",
        "FILL h f 12 2", "REST h 12 3", "REJECT a", "REJECT h", "REJECT d",
        "REJECT b", "OPEN g S 13 1", "OPEN h B 12 3"]


def test_bad_rows_and_empty():
    bad = ["L a B 0 1", "L a S -1 2", "M a S 1 2", "M a B 0 0", "L a B 1 -2",
           "L a S 1.2 1", "L a S 2", "M a ? 0 1", "X a extra", "Q a"]
    assert list(replay(bad + ["X", "M a B 0 1", "M b S 0 2"])) == (
        ["REJECT a"] * len(bad) + ["REJECT ?", "EXPIRE a 1", "EXPIRE b 2"])


def test_atomic_market():
    ex = Exchange()
    ex.register_trader("a", 10, 1)
    ex.register_trader("b", 0, 1)
    ex.submit_limit_order("b", Side.SELL, 4, 1, "b")
    ex.submit_limit_order("a", Side.SELL, 5, 1, "a")
    before = [ex.get_account(t) for t in "ab"]
    for trader, side, error in [("a", Side.BUY, SelfTradeError),
                                ("b", Side.BUY, InsufficientCashError),
                                ("a", Side.SELL, InsufficientSharesError)]:
        with pytest.raises(error):
            ex.submit_market_order(trader, side, 2, "try")
        assert [ex.get_account(t) for t in "ab"] == before
        assert ex.get_trades() == () and ex.get_depth().asks == ((4, 1), (5, 1))


def test_concurrent_retry_large():
    ex = Exchange()
    n = 10**12
    ex.register_trader("a", 7*n)
    ex.register_trader("b", 0, n)
    ex.submit_limit_order("b", Side.SELL, 7, n, "same")
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: ex.submit_market_order("a", Side.BUY, n+1, "same"), range(100)))
    assert len(set(results)) == len(ex.get_trades()) == 1
    assert results[0].status == OrderStatus.EXPIRED and results[0].remaining_quantity == 1
    assert ex.get_account("a").shares == n and ex.get_account("b").cash_paise == 7*n
    with pytest.raises(InvalidOrderError):
        ex.submit_limit_order("a", Side.BUY, 7, n+1, "same")


def test_stress():
    rng = Random(302)
    ex = Exchange()
    traders = "abcd"
    balances = {t: [10**9, 10**6] for t in traders}
    for t in traders:
        ex.register_trader(t, *balances[t])
    active = []
    cancels = markets = count = 0
    for i in range(5000):
        if active and rng.random() < .23:
            o = rng.choice(active)
            ex.cancel_order(o.trader_id, o.order_id)
            cancels += 1
        else:
            side = rng.choice(list(Side))
            t = rng.choice("ab" if side is Side.BUY else "cd")
            qty = rng.randint(1, 40)
            if rng.random() < .32:
                ex.submit_market_order(t, side, qty, str(i))
                markets += 1
            else:
                ex.submit_limit_order(t, side, rng.randint(90, 110), qty, str(i))
        active = list(ex._book.all_open_orders())
        assert len({o.order_id for o in active}) == len(active)
        assert all(o.remaining_quantity > 0 and not o.is_market for o in active)
        bid, ask = ex.get_best_bid_ask()
        assert bid is None or ask is None or bid < ask
        pairs = {}
        for t in traders:
            for f in ex.poll_fills(t):
                pairs.setdefault(f.trade_id, []).append(f)
                signed = f.quantity if f.side is Side.BUY else -f.quantity
                balances[t][0] -= signed * f.price_paise
                balances[t][1] += signed
        for pair in pairs.values():
            a, b = pair
            assert a.side != b.side and a.quantity == b.quantity and a.price_paise == b.price_paise > 0
            count += 1
        for t in traders:
            acct = ex.get_account(t)
            assert [acct.cash_paise, acct.shares] == balances[t]
            own = [o for o in active if o.trader_id == t]
            assert acct.reserved_cash_paise == sum(o.price_paise*o.remaining_quantity for o in own if o.side is Side.BUY)
            assert acct.reserved_shares == sum(o.remaining_quantity for o in own if o.side is Side.SELL)
        assert sum(x[0] for x in balances.values()) == 4*10**9
        assert sum(x[1] for x in balances.values()) == 4*10**6
    assert count == len(ex.get_trades())
    print(f"{markets} markets, {cancels} cancels, {count} trades")
