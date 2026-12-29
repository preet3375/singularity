"""Sequential Guide 02 replay with a private, account-free order book."""
import argparse
from pathlib import Path
import re
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from exchange.errors import ExchangeError
from exchange.matching import MatchingEngine
from exchange.models import Order, OrderStatus, Side
from exchange.order_book import OrderBook

HERE = Path(__file__).resolve().parent
SIDES = {"B": Side.BUY, "S": Side.SELL}


class Replay:
    def __init__(self):
        self.book = OrderBook()
        self.engine = MatchingEngine(self.book)
        self.used = set()

    def event(self, line):
        parts = line.split()
        if not parts:
            return []
        key = parts[1] if len(parts) > 1 else "?"
        reject = [f"REJECT {key}"]
        if parts == ["X", key]:
            try:
                cancelled = self.book.cancel_order(key)
            except ExchangeError:
                return reject
            return [f"CANCEL {key} {cancelled.remaining_quantity}"]
        if len(parts) != 5 or key in self.used:
            return reject
        kind, _, code, price, size = parts
        if kind not in ("L", "M") or code not in SIDES:
            return reject
        if not all(re.fullmatch("[0-9]+", x) for x in (price, size)):
            return reject
        try:
            paise, qty = int(price) * 100, int(size)
        except ValueError:
            return reject
        market = kind == "M"
        if not qty or (paise == 0) != market:
            return reject
        self.used.add(key)
        side = SIDES[code]
        incoming = Order(key, key, key, side, paise, qty, qty, OrderStatus.OPEN,
                         len(self.used), is_market=market)
        trades, order = self.engine.match_exercise(incoming)
        lines = []
        for trade in trades:
            maker = trade.sell_order_id if side is Side.BUY else trade.buy_order_id
            lines.append(f"FILL {key} {maker} {trade.price_paise // 100} {trade.quantity}")
        if left := order.remaining_quantity:
            lines.append(f"EXPIRE {key} {left}" if market else f"REST {key} {paise // 100} {left}")
        return lines


def replay(rows):
    session = Replay()
    for row in rows:
        yield from session.event(row)
    for o in session.book.all_open_orders():
        yield f"OPEN {o.order_id} {o.side.value[0]} {o.price_paise // 100} {o.remaining_quantity}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    local = Path("orders.txt")
    parser.add_argument("path", nargs="?", type=Path, default=local if local.exists() else HERE / local)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with args.path.open(encoding="utf-8-sig") as source:
        result = "".join(line + "\n" for line in replay(source))
    if args.output:
        args.output.write_text(result, encoding="utf-8", newline="\n")
    sys.stdout.write(result)
