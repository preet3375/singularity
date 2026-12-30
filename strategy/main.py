"""Allocate 90% across today's available tickers subject to a 20% cap."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path


def generate(data: Path, out: Path) -> None:
    universe = defaultdict(set)
    with data.open(encoding="utf-8-sig", newline="") as prices:
        for row in csv.DictReader(prices):
            universe[row["date"]].add(row["ticker"])

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("date", "ticker", "weight"))
        for day, symbols in sorted(universe.items()):
            # Round down so even large universes stay within budget.
            units = min(200_000_000, 900_000_000 // len(symbols))
            for symbol in sorted(symbols):
                writer.writerow((day, symbol, f"0.{units:09d}"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    generate(args.data, args.out)
