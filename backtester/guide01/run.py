"""Replay a fixed, predeclared round trip on five daily open/close pairs."""
import argparse
import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path
import re

from backtester.portfolio import Fill, Portfolio

HERE = Path(__file__).resolve().parent
NUMBER = re.compile(r"[0-9]+(?:[.][0-9]+)?")


@dataclass(frozen=True)
class Rule:
    ticker: str
    cash: Decimal
    buy_day: int
    sell_day: int
    quantity: int


PRACTICE = Rule("LAB", Decimal("1000"), 2, 5, 5)
OWN = Rule("ICICIBANK", Decimal("10000"), 1, 4, 6)


def read_days(path: Path) -> list[tuple[date, Decimal, Decimal]]:
    days = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        if next(rows, None) != ["date", "open", "close"]:
            raise ValueError("Expected date,open,close")
        for row in rows:
            if len(row) != 3:
                raise ValueError(f"Expected three fields on line {rows.line_num}")
            text, opening, close = row
            day = date.fromisoformat(text)
            if day.isoformat() != text:
                raise ValueError(f"Expected YYYY-MM-DD on line {rows.line_num}")
            if days and day <= days[-1][0]:
                raise ValueError(f"Dates must be unique and oldest first at {text}")
            if any(not NUMBER.fullmatch(s) or Decimal(s) <= 0 for s in (opening, close)):
                raise ValueError(f"Bad price on {text}")
            days.append((day, Decimal(opening), Decimal(close)))
    if len(days) != 5:
        raise ValueError(f"Expected exactly five trading dates, got {len(days)}")
    return days


def replay(path: Path, rule: Rule, fee_rate: Decimal = Decimal("0.001")) -> list[str]:
    if not fee_rate.is_finite() or fee_rate < 0:
        raise ValueError("Expected a finite, nonnegative fee rate")
    if not 1 <= rule.buy_day < rule.sell_day <= 5 or rule.quantity <= 0:
        raise ValueError("Expected a positive quantity and a buy before the sale")
    account = Portfolio(rule.cash)
    output = []
    previous = None
    trades = {rule.buy_day: rule.quantity, rule.sell_day: -rule.quantity}
    with localcontext() as ctx:
        ctx.prec = 64
        for i, (day, opening, close) in enumerate(read_days(path), start=1):
            trade = trades.get(i, 0)
            fee = abs(trade) * opening * fee_rate
            if trade:
                account.apply_fill(Fill(day.isoformat(), rule.ticker,
                                        "BUY" if trade > 0 else "SELL",
                                        abs(trade), opening, fee))
            shares = account.positions.get(rule.ticker, 0)
            equity = account.cash + shares * close
            returns = "NA NA"
            if previous is not None:
                ratio = close / previous
                returns = f"{100 * (ratio - 1):.2f} {100 * ratio.ln():.2f}"
            output.append(f"{day} {trade} {shares} {fee:.2f} "
                          f"{account.cash:.2f} {equity:.2f} {returns}")
            previous = close
    return output


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--practice", action="store_true", help="use the supplied practice rule and prices")
    cli.add_argument("--prices", type=Path, help="override the selected CSV for a validation run")
    cli.add_argument("--fee-rate", default="0.001", help="fraction of traded value per side")
    cli.add_argument("--output", type=Path, help="save the same five lines in UTF-8")
    args = cli.parse_args()
    rule = PRACTICE if args.practice else OWN
    default = (HERE / "practice" if args.practice else HERE) / "lab_prices.csv"
    path = args.prices or default
    try:
        lines = replay(path, rule, Decimal(args.fee_rate))
        if args.output:
            if args.output.resolve() == path.resolve():
                raise ValueError("Output must differ from input")
            args.output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError, DecimalException, csv.Error) as exc:
        cli.exit(1, f"{exc}\n")
    print(*lines, sep="\n")


if __name__ == "__main__":
    main()
