"""Adversarial session comparisons from CSV input through the exported ledger."""

import csv
from dataclasses import astuple, dataclass, replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from typing import NamedTuple

import pytest

from backtester.data_loader import PriceBar, load_prices
from backtester.engine import BacktestResult, run_backtest
from backtester.execution import Rejection
from backtester.export import export_run
from backtester.history import DecisionContext
from backtester.portfolio import Fill


SOURCE = Path(__file__).parent / "fixtures" / "lookahead.csv"
FILL_DAY = date(2024, 3, 14)
CUTOFF = date(2024, 3, 15)
NEXT = date(2024, 3, 18)


@dataclass(frozen=True)
class Observation:
    day: date
    phase: str
    symbols: tuple[str, ...]
    history: dict[str, tuple[PriceBar, ...]]
    decision: dict[str, D] | None


class Trial(NamedTuple):
    run: BacktestResult
    trace: tuple[Observation, ...]


class Recorder:
    """A strategy factory with a separate callback trace for every invocation."""

    def __init__(self):
        self.traces = []

    def __call__(self):
        trace = []
        self.traces.append(trace)

        def decide(context: DecisionContext):
            # Ask for more than the configured window to catch lookback leaks.
            history = {
                ticker: context.history.trailing(ticker, 99)
                for ticker in context.eligible_symbols
            }
            ready = {
                ticker: bars for ticker, bars in history.items()
                if len(bars) == 3 and bars[-1].date == context.clock
            }
            # Allocate half to each rising symbol, with a two-symbol cap.
            rising = [
                ticker for ticker, (a, b, c) in ready.items()
                if a.close < b.close < c.close
            ]
            weights = {ticker: D("0.5") for ticker in rising[:2]} if ready else None
            trace.append(Observation(
                context.clock, context.phase, context.eligible_symbols, history,
                None if weights is None else weights.copy(),
            ))
            return weights

        return decide


def simulate(bars, factory=None, *, slip=0, fee=0) -> Trial:
    if factory is None:
        factory = Recorder()
    run = run_backtest(
        iter(bars), factory, starting_cash=D("1000"), lookback=3,
        slippage_bps=slip, fee_bps=fee,
    )
    trace = tuple(factory.traces[-1])
    assert [o.day for o in trace] == [s.date for s in run.daily]
    return Trial(run, trace)


def reload_variant(path, bars):
    """Require every adversarial input to pass the real OHLC and key checks."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["date", "ticker", "open", "high", "low", "close", "volume"])
        writer.writerows(astuple(bar) for bar in bars)
    return load_prices(path)


def shock(bars):
    changed = []
    for bar in bars:
        if bar.date <= CUTOFF:
            changed.append(bar)
            continue
        scale = D("1000000") if bar.ticker == "A" else D("0.000001")
        changed.append(replace(
            bar, open=bar.open * scale, high=bar.high * scale,
            low=bar.low * scale, close=bar.close * scale,
        ))
    changed.append(PriceBar(NEXT, "FUTURE", D(9), D(12), D(8), D(11), D(100)))
    return changed


def assert_overlap(reference: Trial, candidate: Trial):
    """Compare all real events, including orders queued at the cutoff close."""
    base, base_trace = reference
    other, other_trace = candidate
    assert base.config == other.config
    assert [o for o in base_trace if o.day <= CUTOFF] == [
        o for o in other_trace if o.day <= CUTOFF
    ], "visible history or decision changed"
    expected = [s for s in base.sessions if s.snapshot.date <= CUTOFF]
    actual = [s for s in other.sessions if s.snapshot.date <= CUTOFF]
    assert len(expected) == len(actual) == 5
    for left, right in zip(expected, actual, strict=True):
        day = left.snapshot.date
        assert left.opening_results == right.opening_results, f"opening outcomes changed on {day}"
        assert left.snapshot == right.snapshot, f"closing balances changed on {day}"
        assert left.queued == right.queued, f"queued orders changed on {day}"


def ledger_through_cutoff(run: BacktestResult, directory):
    ledger = export_run(run, directory) / "ledger.csv"
    with ledger.open(encoding="utf-8", newline="") as source:
        return [
            row for row in csv.DictReader(source)
            if (row["attempt_date"] or row["decision_date"]) <= CUTOFF.isoformat()
        ]


def test_truncated_prefix_keeps_all_events_except_its_artificial_expiry(tmp_path):
    bars = load_prices(SOURCE)
    base = simulate(bars)
    prefix = simulate([bar for bar in bars if bar.date <= CUTOFF])
    assert_overlap(base, prefix)

    pending, = prefix.run.expired_orders
    assert (pending.decision_date, pending.side, pending.quantity) == (CUTOFF, "SELL", 4)
    next_open = base.run.sessions[5].opening_results[0]
    assert next_open.order == pending
    assert isinstance(next_open.outcome, Fill) and next_open.outcome.price == 95

    full_rows = ledger_through_cutoff(base.run, tmp_path / "full")
    prefix_rows = ledger_through_cutoff(prefix.run, tmp_path / "prefix")
    # Only this synthetic end marker lacks the following open in the short run.
    expiry = prefix_rows.pop()
    assert (expiry["status"], expiry["order_id"]) == ("expired", pending.order_id)
    assert prefix_rows == full_rows
    assert [row["status"] for row in full_rows] == ["filled", "rejected", "filled"]


def test_extreme_future_prices_and_new_symbol_do_not_change_prior_events(tmp_path):
    bars = load_prices(SOURCE)
    base = simulate(bars)
    altered = simulate(reload_variant(tmp_path / "shock.csv", shock(bars)))
    assert_overlap(base, altered)
    assert ledger_through_cutoff(base.run, tmp_path / "base") == ledger_through_cutoff(
        altered.run, tmp_path / "altered"
    )
    assert all(o.symbols == ("A", "B") for o in altered.trace if o.day <= CUTOFF)
    first_new = altered.trace[5]
    assert first_new.day == NEXT and first_new.symbols == ("A", "B", "FUTURE")
    assert first_new.history["FUTURE"][0].date == NEXT
    # The queued sale really does encounter the changed open after the cutoff.
    assert base.run.daily[5].equity == 1000
    assert altered.run.daily[5].equity == 380000620


def test_warmup_gap_and_hand_calculated_balances():
    run, trace = simulate(load_prices(SOURCE))
    assert all(o.phase == "close" for o in trace)
    assert [len(o.history["A"]) for o in trace] == [1, 2, 3, 3, 3, 3, 3]
    assert [o.decision for o in trace[:5]] == [
        None, None, {"A": D("0.5"), "B": D("0.5")}, {"A": D("0.5")}, {},
    ]
    assert run.sessions[0].queued == run.sessions[1].queued == ()
    assert [(o.ticker, o.quantity) for o in run.sessions[2].queued] == [("A", 5), ("B", 10)]
    assert trace[3].history["B"] == trace[2].history["B"]
    assert [b.date.day for b in trace[4].history["B"]] == [12, 13, 15]
    rejected, = run.rejections
    assert rejected.order.ticker == "B"
    assert rejected.outcome == Rejection("missing opening bar for B on 2024-03-14")
    assert [(f.ticker, f.side, f.quantity, f.price) for f in run.fills] == [
        ("A", "BUY", 5, 100), ("A", "SELL", 1, 120), ("A", "SELL", 4, 95),
    ]
    assert [s.cash for s in run.daily[:5]] == [1000, 1000, 1000, 500, 620]
    assert [s.equity for s in run.daily[:5]] == [1000, 1000, 1000, 1050, 980]
    assert [(p.ticker, p.quantity, p.mark) for p in run.daily[4].positions] == [("A", 4, 90)]


@pytest.mark.parametrize(
    "slip, fee, price, charge, equity",
    [(0, 0, D("100"), D("0"), D("1050")), (10, 25, D("100.10"), D("1.25125"), D("1048.24875"))],
    ids=["zero-cost", "with-costs"],
)
def test_fill_day_close_edit_preserves_opening_fill(tmp_path, slip, fee, price, charge, equity):
    bars = load_prices(SOURCE)
    changed = [replace(b, close=D("70")) if b.date == FILL_DAY else b for b in bars]
    base, original_trace = simulate(bars, slip=slip, fee=fee)
    variant = reload_variant(tmp_path / "close.csv", changed)
    altered, changed_trace = simulate(variant, slip=slip, fee=fee)
    before, after = base.sessions[3], altered.sessions[3]
    original_fills = [r.outcome for r in before.opening_results if isinstance(r.outcome, Fill)]
    changed_fills = [r.outcome for r in after.opening_results if isinstance(r.outcome, Fill)]
    assert original_fills == changed_fills
    assert [(f.quantity, f.price, f.fee) for f in original_fills] == [(5, price, charge)]
    # By the close the edit is observable. Both the mark and the signal should move.
    assert (before.snapshot.equity, after.snapshot.equity) == (equity, equity - 200)
    assert original_trace[3].decision == {"A": D("0.5")}
    assert changed_trace[3].decision == {}


def test_repeat_after_unrelated_run_has_no_shared_state():
    bars = load_prices(SOURCE)
    factory = Recorder()
    first = simulate(bars, factory)
    simulate([b for b in bars if b.date <= CUTOFF], factory)
    repeated = simulate(bars, factory)
    assert len(factory.traces) == 3
    assert repeated == first


def test_negative_control_detects_fill_priced_at_later_close():
    bars = load_prices(SOURCE)
    base = simulate(bars)
    prefix = simulate([bar for bar in bars if bar.date <= CUTOFF])
    assert_overlap(base, prefix)
    # Corrupt only a test copy, emulating a fill that looked ahead to the close.
    run, trace = prefix
    sessions = list(run.sessions)
    buy, rejected = sessions[3].opening_results
    assert isinstance(buy.outcome, Fill) and buy.outcome.price == 100
    wrong = replace(buy, outcome=replace(buy.outcome, price=D("110")))
    sessions[3] = replace(sessions[3], opening_results=(wrong, rejected))
    corrupted = replace(run, sessions=tuple(sessions))
    with pytest.raises(AssertionError, match="opening outcomes changed on 2024-03-14"):
        assert_overlap(base, Trial(corrupted, trace))
