"""Deterministic CSV tables and manifest for one completed backtest."""

import csv
import json
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

from .engine import BacktestResult
from .execution import CloseOrder, Rejection
from .portfolio import Fill, _MONEY


def _ledger_row(
    order: CloseOrder,
    attempt: date | None = None,
    outcome: Fill | Rejection | None = None,
) -> tuple:
    if isinstance(outcome, Fill):
        status, reason = "filled", ""
        fill_date, phase, price, fee = attempt, "open", outcome.price, outcome.fee
    else:
        fill_date, phase, price, fee = None, "", None, 0
        if isinstance(outcome, Rejection):
            status, reason = "rejected", outcome.reason
        else:
            status, reason = "expired", "end of run before next open"
    return (
        order.decision_date, "close", attempt, "open" if attempt else "",
        fill_date, phase, order.order_id, order.ticker, order.side, order.quantity,
        price, fee, status, reason,
    )


def export_run(
    run: BacktestResult, directory: str | Path, *, scenario: dict[str, str] | None = None
) -> Path:
    """Create a new run directory. A complete export has a manifest written last."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=False)
    previous = run.config.starting_cash
    total_fees = Decimal(0)
    with (
        localcontext(_MONEY),
        (target / "daily.csv").open("x", encoding="utf-8", newline="") as daily_file,
        (target / "positions.csv").open("x", encoding="utf-8", newline="") as positions_file,
        (target / "ledger.csv").open("x", encoding="utf-8", newline="") as ledger_file,
    ):
        daily = csv.writer(daily_file, lineterminator="\n")
        positions = csv.writer(positions_file, lineterminator="\n")
        ledger = csv.writer(ledger_file, lineterminator="\n")
        daily.writerow((
            "date", "cash", "market_value", "equity", "daily_return",
            "daily_pnl", "cumulative_pnl", "fees",
        ))
        positions.writerow(("date", "ticker", "quantity", "mark_date", "mark", "market_value"))
        ledger.writerow((
            "decision_date", "decision_phase", "attempt_date", "attempt_phase",
            "fill_date", "fill_phase", "order_id", "ticker", "side", "quantity",
            "execution_price", "fee", "status", "reason",
        ))

        for day in run.sessions:
            snapshot = day.snapshot
            fees = Decimal(0)
            for result in day.opening_results:
                ledger.writerow(_ledger_row(result.order, snapshot.date, result.outcome))
                if isinstance(result.outcome, Fill):
                    fees += result.outcome.fee
            total_fees += fees
            daily.writerow((
                snapshot.date, snapshot.cash, snapshot.market_value, snapshot.equity,
                snapshot.daily_return, snapshot.equity - previous, snapshot.cumulative_pnl, fees,
            ))
            previous = snapshot.equity
            for p in snapshot.positions:
                positions.writerow((
                    snapshot.date, p.ticker, p.quantity, p.mark_date, p.mark, p.market_value,
                ))
        for order in run.expired_orders:
            ledger.writerow(_ledger_row(order))

    manifest = {
        "schema_version": 1,
        "input_sha256": run.input_sha256,
        "input_format": "ordered JSON lines of date,ticker,open,high,low,close,volume strings",
        "config": {
            "starting_cash": str(run.config.starting_cash).upper(),
            "lookback": run.config.lookback,
            "slippage_bps": str(run.config.slippage_bps).upper(),
            "fee_bps": str(run.config.fee_bps).upper(),
            "strategy_id": run.config.strategy_id,
        },
        "assumptions": {
            "currency": "virtual INR",
            "precision_digits": _MONEY.prec,
            "returns": "fractional equity change, blank for zero base",
            "sizing": "long only, whole shares floored at decision close",
            "execution": "next observed open, sells before buys, full fills or rejection",
            "costs": "adverse slippage on open, fees on executed notional",
            "missing_data": "reject missing open, fail on missing held close",
            "end_of_run": "expire remaining orders without liquidating holdings",
        },
        "sessions": len(run.sessions),
        "total_fees": str(total_fees).upper(),
    }
    if scenario is not None:
        manifest["scenario"] = scenario
    with (target / "manifest.json").open("x", encoding="utf-8", newline="") as output:
        json.dump(manifest, output, indent=2, sort_keys=True)
        output.write("\n")
    return target
