"""Independent examples for the v1 CSV and TCP contracts."""
import csv
import json
from decimal import Decimal as D

import pytest

from backtester.main import read_inputs, simulate
from bots.main import MarketMaker
from exchange.protocol import Session
from strategy.main import generate
from submission.check import check_files, check_network


def test_entry_points(tmp_path):
    check_files(tmp_path)
    check_network()


def test_capped_daily_universe(tmp_path):
    prices, weights = tmp_path / "prices", tmp_path / "weights"
    rows = [f"2026-09-{n:02d},Q{i},1,1,1,1,1" for n in [7, 1, 4, 5, 11] for i in range(n)]
    prices.write_text("date,ticker,open,high,low,close,volume\n" + "\n".join(rows))
    generate(prices, weights)
    totals = {}
    with weights.open() as file:
        for row in csv.DictReader(file):
            day = row["date"]
            w = D(row["weight"])
            assert 0 < w <= D("0.2")
            totals[day] = totals.get(day, 0) + w
    assert all(v <= 1 for v in totals.values())
    assert totals["2026-09-05"] == D("0.90")


@pytest.mark.parametrize("decisions,expected", [
    ("", [1000, 1000, 1000]),
    ("06,A,1", [1000, 1000, 1000]),  # no open after final close
    ("10,A,1", [1000, 1000, 1000]),
    ("01,A,1", [1090, 1190, 890]),  # pre-first-open entry, then drift
    ("02,A,1", [1000, 1190, 890]),  # fractional open entry, costs on buys
    ("02,B,1", [1000, 990, 1490]),
    ("03,A,1", [1000, 1190, 890]),  # weekend
    ("02,B,1;04,A,1", [1000, 1190, 890]),  # latest pending only
    ("02,A,0.5;05,A,0", [1000, 1095, 891]),  # sell 5 at 80, cost 4
    ("02,A,0.5;05,B,0.5", [1000, 1095, 1110.275]),
    ("02,A,0.5;02,B,0.5", [1000, 1090, 1190]),
    ("02,ABSENT,1", [1000, 1000, 1000]),
    ("02,A,0", [1000, 1000, 1000]),
])
def test_accounting(tmp_path, decisions, expected):
    prices, weights = tmp_path / "p.csv", tmp_path / "w.csv"
    prices.write_bytes(("date,ticker,open,high,low,close,volume\r\n"
                        "2026-01-06,B,20,30,20,30,10\r\n"
                        "2026-01-05,A,100,120,100,120,10\r\n"
                        "2026-01-02,A,100,110,100,110,10\r\n"
                        "2026-01-05,B,20,20,20,20,10\r\n"
                        "2026-01-06,A,80,90,80,90,10\r\n").encode("utf-8-sig"))
    weights.write_bytes(("date,ticker,weight\r\n" + "".join(
        f"2026-01-{line}\r\n" for line in reversed(decisions.split(";")) if line
    )).encode("utf-8-sig"))
    result = list(simulate(*read_inputs(prices, weights), D(1000), D("0.01")))
    assert [date for date, _ in result] == ["2026-01-02", "2026-01-05", "2026-01-06"]
    assert [v for _, v in result] == list(map(lambda v: D(str(v)), expected))


def test_halt_carry_exclusion_and_lapsed_target():
    bars = {"1": {"A": (10, 12)}, "2": {"B": (5, 10)},
            "3": {"A": (11, 15), "B": (10, 12)}}
    targets = {"0": {"A": D(".5")}, "1": {"B": D(1)}}
    # A's 50 shares stay frozen, only 500 can buy B. A remains on resumption.
    assert list(simulate(bars, targets, D(1000), D(0))) == [
        ("1", 1100), ("2", 1600), ("3", 1950)]


def test_no_turnover_no_fee():
    bars = {str(n): {"A": (10, 10)} for n in range(1, 4)}
    targets = {"0": {"A": D("0.5")}, "1": {"A": D("0.625")}}
    assert list(simulate(bars, targets, D(1000), D("0.4"))) == [
        ("1", 800), ("2", 800), ("3", 800)]


@pytest.mark.parametrize("bad", ["-0.001", "NaN", "1.000000002"])
def test_invalid_weight(tmp_path, bad):
    prices, weights = tmp_path / "p", tmp_path / "w"
    prices.write_text("date,ticker,open,high,low,close,volume\n")
    weights.write_text("date,ticker,weight\n2026-01-02,X," + bad)
    with pytest.raises(ValueError):
        read_inputs(prices, weights)


def submit(session, msg, sender=1):
    return session.process(sender, json.dumps(msg).encode() + b"\n")


def order(key="x", **changes):
    return dict({"type": "new_order", "side": "buy", "qty": 10, "price": 100,
                 "client_id": key}, **changes)


@pytest.mark.parametrize("line", [
    b"null", b"[]", b"{", b"{}", b"\xff", b'{"type":"step"}',
    b'{"type":"cancel","order_id":true}', b'{"type":"cancel","order_id":1.0}',
    b'{"type":"reset","tick":2}', b'{"type":"reset","tick":true}',
    b'{"type":"new_order"}', b'{"type":"new_order","client_id":""}',
    b'{"type":"new_order","client_id":"q","order_type":"stop"}',
    b'{"type":"reset","extra":NaN}', b'\xef\xbb\xbf{"type":"reset"}',
    b'{"type":"reset"}'.ljust(4096), json.dumps(order("a"*33)).encode(),
])
def test_malformed(line):
    session = Session()
    replies, book = session.process(4, line + b"\n")
    assert replies == [(4, {"type": "error", "reason": "malformed"})]
    assert book["seq"] == 1
    assert session.process(4, b'{"type":"reset"}'.ljust(4095) + b"\n")[1]["seq"] == 0


@pytest.mark.parametrize("change,reason", [
    (dict(side="BUY", qty=0), "bad_side"), (dict(side=None), "bad_side"),
    (dict(qty=1.0), "bad_qty"), (dict(qty=False), "bad_qty"),
    (dict(qty=0, price=-1), "bad_qty"), (dict(price=1.0), "bad_price"),
    (dict(price=True), "bad_price"), (dict(price=0), "bad_price"),
    (dict(price=101), "off_tick"),
])
def test_rejection_and_client_id_scope(change, reason):
    session = Session()
    submit(session, dict(type="reset", tick=5))
    for msg, expected in [(order(**change), reason), (order(), "duplicate_client_id")]:
        replies, _ = submit(session, msg)
        assert replies[0][1]["reason"] == expected
    assert submit(session, order(), 2)[0][0][1]["status"] == "accepted"
    submit(session, dict(type="reset"))
    assert submit(session, order(price=101))[0][0][1]["reason"] == "off_tick"


def test_fifo_sweep_self_trade_and_market_remainder():
    s = Session()
    for key, owner, price in [("a", 1, 105), ("b", 2, 100), ("c", 3, 100)]:
        _, book = submit(s, order(key, price=price, side="sell"), owner)
    assert book["asks"] == ((100, 20), (105, 10))
    replies, book = submit(s, order("d", order_type="market", price=None, qty=35))
    assert [client for client, _ in replies] == [1, 1, 2, 1, 3, 1, 1, 1]
    fills = [msg for _, msg in replies[1:-1]]
    assert [f["order_id"] for f in fills] == [4, 2, 4, 3, 4, 1]
    assert [f["trade_id"] for f in fills] == [1, 1, 2, 2, 3, 3]
    assert [f["remaining"] for f in fills] == [25, 0, 15, 0, 5, 0]
    assert [f["price"] for f in fills] == [100]*4 + [105]*2
    assert replies[-1][1] == dict(type="cancelled", order_id=4,
                                  remaining=5, reason="market_unfilled")
    assert book == dict(type="book_update", seq=4, bids=(), asks=(), last_trade=105)
    for oid, reason in [(4, "already_cancelled"), (2, "already_filled"), (9, "unknown_order")]:
        assert submit(s, dict(type="cancel", order_id=oid))[0][0][1]["reason"] == reason


def test_depth_cancel_partial_and_reset():
    s = Session()
    for i in range(8):
        _, book = submit(s, order(str(i), price=100+i))
    assert book["bids"] == tuple((n, 10) for n in range(107, 102, -1))
    replies, book = submit(s, order("take", side="sell", price=90, qty=3), 2)
    assert book["bids"][0] == (107, 7)
    cancel = dict(type="cancel", order_id=8)
    assert submit(s, cancel, 2)[0][0][1]["reason"] == "not_owner"
    replies, book = submit(s, cancel)
    assert replies[0][1]["remaining"] == 7 and book["bids"][0] == (106, 10)
    assert submit(s, cancel)[0][0][1]["reason"] == "already_cancelled"
    assert submit(s, dict(type="reset")) == ([], dict(
        type="book_update", seq=0, bids=(), asks=(), last_trade=None))
    assert submit(s, cancel)[0][0][1]["reason"] == "unknown_order"


def test_bot_respects_limits_and_freeze():
    bot = MarketMaker(dict(tick=5, max_inventory=10, max_msgs_per_step=1))
    bot.receive(dict(type="book_update", bids=[[100, 10]], asks=[[110, 10]], last_trade=None))
    step = dict(type="step", n=2, inventory=10)
    sell, done = bot.receive(step)
    assert sell["side"] == "sell" and sell["qty"] <= 10
    assert bot.receive(step) == [done]  # unacknowledged quote is still reserved
    bot.receive(dict(type="frozen"))
    assert bot.receive(step) == [done]
