"""Measure one offline synthetic scenario, including CSV loading and export."""

import argparse
import csv
import json
import os
import platform
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

from . import runner


SESSIONS = 1250
TICKERS = 30


def generate(path: Path) -> tuple[date, date, int]:
    """Write deterministic synthetic weekdays, with no exchange holiday model."""
    first = date(2020, 1, 6)
    rows = 0
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("date", "ticker", "open", "high", "low", "close", "volume"))
        for i in range(SESSIONS):
            day = first + timedelta(days=i + 2 * (i // 5))
            for j in range(TICKERS):
                opening = 100 + 5 * j + (i + j) % 17
                close = opening + (i + j) % 3 - 1
                writer.writerow((day, f"SYN{j:02}", opening, opening + 2, opening - 2,
                                 close, 10000 + j))
                rows += 1
    return first, day, rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=False)
    source = output / "synthetic.csv"
    first, last, rows = generate(source)
    args = [
        "--case", "synthetic30", str(source), str(first), str(last), "equal90",
        "--data-kind", "synthetic", "--output", str(output), "--cash", "1000000",
        "--lookback", "20", "--slippage-bps", "10", "--fee-bps", "5",
    ]
    start = perf_counter()
    status = runner.main(args)
    elapsed = perf_counter() - start
    if status:
        return status
    measurement = {
        "data_kind": "synthetic", "rows": rows, "tickers": TICKERS, "sessions": SESSIONS,
        "elapsed_seconds": elapsed, "runner_args": args,
        "platform": platform.platform(), "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(), "python": platform.python_version(),
    }
    with (output / "measurement.json").open("x", encoding="utf-8") as result:
        json.dump(measurement, result, indent=2)
    print(json.dumps(measurement))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
