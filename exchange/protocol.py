"""Contract 2 wire rules around the existing price-time matching engine."""
import json
from itertools import count

from exchange.matching import MatchingEngine
from exchange.models import Order, OrderStatus, Side
from exchange.order_book import OrderBook


def invalid_number(value):
    raise ValueError(value)


def decode(line: bytes):
    """Distinguish malformed envelopes from orders that require rejection acks."""
    if len(line) > 4096 or not line.endswith(b"\n"):
        return None
    try:
        msg = json.loads(line.decode("utf-8"), parse_constant=invalid_number)
    except (ValueError, RecursionError):
        return None
    if not isinstance(msg, dict):
        return None
    kind = msg.get("type")
    if kind == "reset":
        tick = msg.get("tick", 1)
        if type(tick) is int and tick in (1, 5, 10):
            return msg
    elif kind == "cancel":
        if type(msg.get("order_id")) is int:
            return msg
    elif kind == "new_order":
        key = msg.get("client_id")
        if (isinstance(key, str) and 1 <= len(key) <= 32
                and msg.get("order_type", "limit") in ("limit", "market")):
            return msg
    return None


def rejection(msg, tick, duplicate):
    if msg.get("side") not in ("buy", "sell"):
        return "bad_side"
    if type(msg.get("qty")) is not int or msg["qty"] < 1:
        return "bad_qty"
    if msg.get("order_type") != "market":
        if type(msg.get("price")) is not int or msg["price"] <= 0:
            return "bad_price"
        if msg["price"] % tick:
            return "off_tick"
    if duplicate:
        return "duplicate_client_id"
    return None


class Session:
    def __init__(self):
        self.reset(1)

    def reset(self, tick):
        self.tick = tick
        self.seq = 0
        self.last = None
        self.book = OrderBook()
        self.engine = MatchingEngine(self.book)
        self.owners = {}
        self.closed = {}
        self.used = set()
        self.trade_ids = count(1)

    def process(self, sender: int, line: bytes):
        """Return ordered private messages and a single final public snapshot."""
        msg = decode(line)
        self.seq += 1
        private = []
        if msg is None:
            private.append((sender, {"type": "error", "reason": "malformed"}))
        elif msg["type"] == "reset":
            self.reset(msg.get("tick", self.tick))
        elif msg["type"] == "cancel":
            private.append((sender, self.cancel(sender, msg["order_id"])))
        else:
            private = self.place(sender, msg)
        bids, asks = self.book.get_depth(5)
        return private, dict(type="book_update", seq=self.seq, bids=bids,
                             asks=asks, last_trade=self.last)

    def cancel(self, sender, oid):
        ack = {"type": "ack", "for": "cancel", "order_id": oid}
        if oid not in self.owners:
            reason = "unknown_order"
        elif oid in self.closed:
            reason = self.closed[oid]
        elif self.owners[oid] != sender:
            reason = "not_owner"
        else:
            order = self.book.cancel_order(str(oid))
            self.closed[oid] = "already_cancelled"
            return dict(ack, status="cancelled", remaining=order.remaining_quantity)
        return dict(ack, status="rejected", reason=reason)

    def place(self, sender, msg):
        key = (sender, msg["client_id"])
        reason = rejection(msg, self.tick, key in self.used)
        self.used.add(key)
        ack = {"type": "ack", "for": "new_order", "client_id": msg["client_id"]}
        if reason:
            return [(sender, dict(ack, status="rejected", reason=reason))]

        oid = len(self.owners) + 1
        self.owners[oid] = sender
        market = msg.get("order_type") == "market"
        side = Side(msg["side"].upper())
        # Internal identities are per order, so a connection can cross its own
        # quotes. Only the simulator manages cash and inventory in this mode.
        order = Order(order_id=str(oid), trader_id=str(oid), client_order_id=str(oid),
                      side=side, price_paise=0 if market else msg["price"],
                      quantity=msg["qty"], remaining_quantity=msg["qty"],
                      status=OrderStatus.OPEN, sequence=oid, is_market=market)
        trades, final = self.engine.match_exercise(order)
        replies = [(sender, dict(ack, status="accepted", order_id=oid))]
        remaining = order.quantity
        for trade in trades:
            maker_id = trade.sell_order_id if side == Side.BUY else trade.buy_order_id
            maker = self.book.get_order(maker_id)
            remaining -= trade.quantity
            self.last = trade.price_paise
            fill = dict(type="fill", trade_id=next(self.trade_ids),
                        price=self.last, qty=trade.quantity)
            # A resting order is encountered at most once in this sweep.
            for item, left in ((order, remaining), (maker, maker.remaining_quantity)):
                number = int(item.order_id)
                replies.append((self.owners[number], dict(
                    fill, order_id=number, side=item.side.lower(), remaining=left)))
                if not left:
                    self.closed[number] = "already_filled"
        if final.status == OrderStatus.EXPIRED:
            self.closed[oid] = "already_cancelled"
            replies.append((sender, dict(type="cancelled", order_id=oid,
                                         remaining=remaining, reason="market_unfilled")))
        return replies
