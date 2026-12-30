"""Event Horizon v1 fractional-share accounting, separate from the whole-share lab."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ZERO = Decimal(0)


def read_inputs(prices: Path, weights: Path):
    bars = defaultdict(dict)
    targets = defaultdict(dict)
    with prices.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            day, symbol = row["date"], row["ticker"]
            if symbol in bars[day]:
                raise ValueError(f"Duplicate price: {day} {symbol}")
            opening, close = Decimal(row["open"]), Decimal(row["close"])
            if any(not p.is_finite() or p <= 0 for p in (opening, close)):
                raise ValueError(f"Invalid price: {day} {symbol}")
            bars[day][symbol] = opening, close
    with weights.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            day, symbol = row["date"], row["ticker"]
            weight = Decimal(row["weight"])
            if symbol in targets[day] or not weight.is_finite() or weight < 0:
                raise ValueError(f"Invalid or duplicate weight: {day} {symbol}")
            targets[day][symbol] = weight
    for day, target in targets.items():
        if sum(target.values()) > Decimal("1.000000001"):
            raise ValueError(f"Portfolio weight exceeds 1: {day}")
    return bars, targets


def simulate(bars, targets, cash: Decimal, cost: Decimal):
    shares = {}
    marks = {}
    decisions = iter(sorted(targets))
    pending = next(decisions, None)

    for day, quotes in sorted(bars.items()):
        # Only the latest strictly earlier decision applies, including holidays.
        target = None
        while pending is not None and pending < day:
            target = targets[pending]
            pending = next(decisions, None)
        if target is not None:
            # A halted position cannot finance today's trades. Size every trade
            # from the same pre-fee open value, even when cash goes negative.
            value = cash + sum(q * quotes[s][0] for s, q in shares.items() if s in quotes)
            for symbol in sorted((shares.keys() | target.keys()) & quotes.keys()):
                opening = quotes[symbol][0]
                quantity = target.get(symbol, ZERO) * value / opening
                traded = (quantity - shares.get(symbol, ZERO)) * opening
                cash -= traded + abs(traded) * cost
                if quantity:
                    shares[symbol] = quantity
                else:
                    shares.pop(symbol, None)

        for symbol in shares:
            if symbol in quotes:
                marks[symbol] = quotes[symbol][1]
        yield day, cash + sum(q * marks[s] for s, q in shares.items())


def main() -> None:
    parser = argparse.ArgumentParser()
    for name in ("prices", "weights", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--cash", required=True, type=Decimal)
    parser.add_argument("--cost", required=True, type=Decimal)
    args = parser.parse_args()
    bars, targets = read_inputs(args.prices, args.weights)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("date", "equity"))
        writer.writerows(simulate(bars, targets, args.cash, args.cost))


if __name__ == "__main__":
    main()
