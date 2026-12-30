"""Conservative two-sided quotes for the Event Horizon step simulator."""
import argparse
import json
import socket
from itertools import count


class MarketMaker:
    def __init__(self, start):
        self.tick = start["tick"]
        self.limit = min(100, start["max_inventory"])
        self.budget = min(5, start["max_msgs_per_step"])
        self.active = {}
        self.pending = {}
        self.counter = count(1)
        self.book = None
        self.frozen = False

    def receive(self, msg):
        kind = msg["type"]
        if kind == "book_update":
            self.book = msg
        elif kind == "ack" and msg["for"] == "new_order":
            order = self.pending.pop(msg["client_id"], None)
            if order and msg["status"] == "accepted":
                self.active[msg["order_id"]] = order
        elif kind == "ack" and msg["for"] == "cancel":
            if msg["status"] == "cancelled" or msg.get("reason") in (
                "already_filled", "already_cancelled", "unknown_order"
            ):
                self.active.pop(msg["order_id"], None)
        elif kind == "fill" and msg["order_id"] in self.active:
            order = self.active[msg["order_id"]]
            if msg["remaining"]:
                order["qty"] = msg["remaining"]
            else:
                self.active.pop(msg["order_id"])
        elif kind == "cancelled":
            self.active.pop(msg["order_id"], None)
        elif kind == "frozen":
            self.frozen = True
        elif kind == "step":
            return [*self.quote(msg["inventory"]), {"type": "end_step", "n": msg["n"]}]
        return []

    def quote(self, inventory):
        if self.frozen or not self.book:
            return []
        book = self.book
        bid = book["bids"][0][0] if book["bids"] else None
        ask = book["asks"][0][0] if book["asks"] else None
        anchor = book["last_trade"] or bid or ask
        if anchor is None:
            return []
        prices = {"buy": bid or min(anchor, ask or anchor) - self.tick,
                  "sell": ask or max(anchor, bid or anchor) + self.tick}
        capacity = {"buy": self.limit - inventory, "sell": self.limit + inventory}
        actions = []
        # Reserve full exposure until the simulator confirms cancellation.
        # Never replace a still-live order on the same side.
        occupied = set()
        for oid, order in self.active.items():
            side = order["side"]
            occupied.add(side)
            if order["price"] != prices[side] or order["qty"] > capacity[side]:
                actions.append({"type": "cancel", "order_id": oid})
        occupied.update(order["side"] for order in self.pending.values())
        for side in ("buy", "sell"):
            if len(actions) >= self.budget:
                break
            if side in occupied or capacity[side] <= 0 or prices[side] <= 0:
                continue
            key = f"q{next(self.counter)}"
            order = dict(type="new_order", client_id=key, side=side,
                         price=prices[side], qty=min(5, capacity[side]))
            self.pending[key] = order.copy()
            actions.append(order)
        return actions[:self.budget]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()
    with socket.create_connection((args.host, args.port)) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with sock.makefile("rb") as stream:
            for line in stream:
                msg = json.loads(line)
                if msg["type"] == "session_start":
                    bot = MarketMaker(msg)
                elif msg["type"] == "session_end":
                    break
                else:
                    replies = bot.receive(msg)
                    if replies:
                        sock.sendall(b"".join(json.dumps(r, separators=(",", ":")).encode()
                                              + b"\n" for r in replies))


if __name__ == "__main__":
    main()
