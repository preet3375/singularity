"""Provisional offline CLI. Each --case gets a fresh engine and export directory."""

import argparse
import json
import re
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from pathlib import Path

from .data_loader import _decimal, load_prices
from .engine import Strategy, run_backtest
from .execution import _rate
from .export import export_run
from .history import DecisionContext
from .portfolio import _MONEY, _validate_money


def _cash() -> Strategy:
    return lambda context: None


def _equal90() -> Strategy:
    """Toy load generator. Split 9,000 whole basis points over today's symbols."""
    def decide(context: DecisionContext) -> dict[str, Decimal]:
        today = [
            ticker for ticker in context.eligible_symbols
            if context.history.trailing(ticker, 1)[0].date == context.clock
        ]
        weight = Decimal(9000 // len(today)) / 10000
        return dict.fromkeys(today, weight)

    return decide


_STRATEGIES = {"cash": _cash, "equal90": _equal90}


def _day(text: str) -> date:
    try:
        day = date.fromisoformat(text)
        if day.isoformat() == text:
            return day
    except ValueError:
        pass
    raise ValueError(f"invalid date {text!r}, expected YYYY-MM-DD")


def _cost(name: str, text: str) -> Decimal:
    bps = _decimal(name, text)
    # Execution normally validates rates on a fill. Check even a cash-only run.
    try:
        with localcontext(_MONEY):
            _rate(name, bps)
    except DecimalException as exc:
        raise ValueError(f"{name} exceeds accounting precision") from exc
    return bps


def _run_case(
    args: argparse.Namespace, case_id: str, csv_path: str, start: str, end: str, strategy: str,
) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", case_id):
        raise ValueError("invalid case ID, use letters, digits, hyphens or underscores")
    target = args.output / case_id
    if target.exists():
        raise FileExistsError(f"output already exists: {target}")
    first, last = _day(start), _day(end)
    if first > last:
        raise ValueError("start date is after end date")
    if strategy not in _STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}, choose cash or equal90")
    cash = _decimal("cash", args.cash)
    _validate_money("cash", cash)
    if not cash:
        raise ValueError("cash must be positive")
    if not re.fullmatch(r"[0-9]+", args.lookback) or int(args.lookback) < 1:
        raise ValueError("lookback must be a positive integer")
    slippage = _cost("slippage_bps", args.slippage_bps)
    fee = _cost("fee_bps", args.fee_bps)

    bars = [bar for bar in load_prices(csv_path) if first <= bar.date <= last]
    if not bars:
        raise ValueError(f"no observations from {start} through {end}")
    run = run_backtest(
        bars, _STRATEGIES[strategy], strategy_id=strategy, starting_cash=cash,
        lookback=int(args.lookback), slippage_bps=slippage, fee_bps=fee,
    )
    export_run(run, target, scenario={
        "id": case_id, "data_kind": args.data_kind, "start": start, "end": end,
    })
    return {
        "output": str(target), "rows": len(bars), "sessions": len(run.sessions),
        "fills": len(run.fills), "rejections": len(run.rejections),
        "final_equity": str(run.sessions[-1].snapshot.equity),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--case", action="append", nargs=5, required=True,
        metavar=("ID", "CSV", "START", "END", "STRATEGY"),
        help="inclusive YYYY-MM-DD range, strategy cash or equal90",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data-kind", choices=("synthetic", "local"), required=True)
    for option in ("cash", "lookback", "slippage-bps", "fee-bps"):
        parser.add_argument(f"--{option}", required=True)
    args = parser.parse_args(argv)

    seen = set()
    failed = False
    for case_id, *fields in args.case:
        record = {"id": case_id, "data_kind": args.data_kind}
        try:
            if case_id.casefold() in seen:
                raise ValueError("duplicate case ID")
            seen.add(case_id.casefold())
            record.update(_run_case(args, case_id, *fields), status="success")
        except Exception as exc:
            # Case boundary: a bad feed, engine failure or I/O error must not
            # suppress the following cases. Interrupts still stop the batch.
            failed = True
            record.update(status="failure", reason=f"{type(exc).__name__}: {exc}")
        print(json.dumps(record, sort_keys=True), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
