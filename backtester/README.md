# Singularity backtester

Member 2's local prototype reads price CSVs, builds decision-time snapshots,
sizes target positions, settles simulated orders at the next open and values
holdings at the close. The local engine accepts a strategy factory.
The examples use synthetic data and virtual cash.

## Week 1 submission

The Event Horizon [CSV entry point](main.py) takes `--prices`, `--weights`,
`--cash`, `--cost` and `--out`. It handles fractional targets and the v1
holiday and halt rules. See the [submission checks](../submission/README.md).

Run `python -m backtester.guide01.run` from the repository root for the
[Guide 01 five-day replay](guide01/README.md). Add `--practice` for the
supplied example. This exercise uses three input columns and an exact share
count. The general backtester retains its seven-column input and weights.
See [practice checks and the calculator comparison](guide01/VALIDATION.md)
and [the current data review](../research/WEEK1_DATA_REVIEW.md).

## Local scenario runner

The separate local [CLI](runner.py) uses virtual INR and two toy strategies.
Run from the repository root after [setup](#powershell-setup).

Repeat `--case ID CSV START END STRATEGY` for a batch. Each case validates
the [whole CSV](#load-prices) before selecting observed dates in the inclusive
`YYYY-MM-DD` range. History starts empty at the first selected session.
A reversed or empty range fails. Each case creates a fresh strategy, portfolio
and output directory. IDs must start with an ASCII letter or digit and can
then include letters, digits, underscores and hyphens. Use unique IDs ignoring
case. Existing case directories are never overwritten.

- `cash` makes no decisions. `equal90` splits 9,000 basis points across
  tickers with a bar at that close, rounding each weight down to whole
  basis points. Leftover cash stays idle. Existing valuation, next-open
  execution and expiry rules apply.
- All cases share positive starting `--cash`, positive integer `--lookback`,
  finite `--slippage-bps` and `--fee-bps` in [0, 10000) and `--data-kind`
  (`synthetic` for generated inputs or `local` for local historical data).
  Use separate invocations for different settings or data kinds.
- Standard output has one JSON line per case in input order. Success includes
  the output path, counts and final equity as decimal text. Failure includes
  a reason. Exit codes are `0` for all successful, `1` for any case failure
  and `2` for invalid CLI syntax before batch processing. A rejected trade
  within a completed simulation is a ledger event.
- Each success writes the [four run files](#trade-ledger-and-result-files)
  under `OUTPUT/ID`. Keep each set together. The manifest's `scenario` field
  records the ID, input kind and requested dates. Treat interrupted writes
  as incomplete and use a new ID or output path to retry.

### Synthetic mixed batch

Use fresh paths under the ignored `backtester/runs/` directory for each
example and change the directory names on repeat runs.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
$Csv = 'backtester/tests/fixtures/single_ticker.csv'
$Out = 'backtester/runs/task12-batch'
$Options = @('--data-kind','synthetic','--cash','1000','--lookback','2','--slippage-bps','0','--fee-bps','0')
& $P -B -m backtester.runner @Options --output $Out `
    --case trade $Csv 2024-02-29 2024-03-01 equal90 `
    --case bad $Csv 2024-03-01 2024-02-29 cash `
    --case idle $Csv 2024-02-28 2024-03-01 cash
$LASTEXITCODE
Get-Content "$Out/trade/daily.csv","$Out/idle/daily.csv"
Test-Path "$Out/bad"
```

Expect success, failure (dates reversed), success, then exit code `1`.
`trade` finishes at ₹1,112.50, `idle` stays at ₹1,000 and `Test-Path`
returns `False`. For a single case pass only the first `--case` with a
fresh output path.

### Synthetic runtime check

[The benchmark](benchmark.py) writes 30 synthetic tickers for 1,250 weekdays
from 2020-01-06 through 2024-10-18, without holiday adjustments or randomness.
It runs `equal90` once with ₹1,000,000 virtual cash, lookback 20, 10 bps
slippage and 5 bps fees. `perf_counter` measures the runner from argument
parsing through CSV validation, simulation, export and JSON status. CSV
generation, interpreter startup and measurement reporting are excluded.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m backtester.benchmark --output backtester/runs/task12-synthetic
```

The new directory contains `synthetic.csv`, `synthetic30/` and
`measurement.json` with machine context, arguments, row count and seconds.
For an optional separate profile, use the same input and compare all four
file hashes. Profiling adds overhead. See [Task 12 validation](../VALIDATION.md#task-12--scenario-runner-and-runtime-check)
for the synthetic measurements and limitations.

```powershell
$D = 'backtester/runs/task12-synthetic'
& $P -B -m cProfile -o "$D/synthetic.prof" -m backtester.runner --case synthetic30 "$D/synthetic.csv" 2020-01-06 2024-10-18 equal90 --output "$D/profile" --data-kind synthetic --cash 1000000 --lookback 20 --slippage-bps 10 --fee-bps 5
& $P -B -c "import pstats; pstats.Stats('$D/synthetic.prof').strip_dirs().sort_stats('cumulative').print_stats(22)"
foreach ($f in 'daily.csv','positions.csv','ledger.csv','manifest.json') {
    (Get-FileHash "$D/synthetic30/$f").Hash -eq (Get-FileHash "$D/profile/synthetic30/$f").Hash
}
```

## Chronological backtest

Call [run_backtest](engine.py) with date-ordered `PriceBar` records and a
factory that creates a fresh strategy for each run. The engine creates a new
portfolio with the supplied virtual cash. Keep mutable strategy state inside
the factory. For a replay, pass the same reusable bars or a new iterator.

Each distinct observed date is one market session. Supply all market sessions
in order, including special sessions. The engine cannot detect a date missing
from the entire feed.

1. Attempt the previous close's queued orders once, using only opening prices
   dated today. Apply successful fills and costs. A missing open rejects the
   affected order, even when an older bar exists.
2. Mark current holdings at today's close. A missing held close raises
   `MissingValuationError`. The engine uses strict valuation.
3. Call the strategy once with a bounded `DecisionContext` at the close.
   Return [target weights](#position-sizing-and-rebalancing), `None` to hold,
   or `{}` to target cash. Queue whole-share deltas for the next market open.

Each entry in `run.sessions` stores the day's `opening_results`, closing
`snapshot` and orders `queued` at that close. Match opening results to the
session date via `snapshot.date`. `run.fills` contains settled fills and
`run.rejections` pairs rejected orders with their reasons. The last close's
queue becomes `run.expired_orders` without another execution attempt. Any
remaining holdings keep their final mark. Empty input returns no sessions.

### Three-session example

```python
from datetime import date
from decimal import Decimal as D
from backtester.data_loader import PriceBar
from backtester.engine import run_backtest

bars = [
    PriceBar(date(2024, 3, 1), "A", D(95), D(102), D(94), D(100), D(1000)),
    PriceBar(date(2024, 3, 4), "A", D(100), D(115), D(90), D(110), D(1000)),
    PriceBar(date(2024, 3, 5), "A", D(120), D(125), D(85), D(90), D(1000)),
]

def make_script():
    decisions = iter([{"A": D("0.5")}, {}, {"A": 1}])
    return lambda context: next(decisions)

run = run_backtest(
    bars, make_script, starting_cash=D("1000"), lookback=2,
    slippage_bps=0, fee_bps=0,
)
print([day.snapshot.equity for day in run.sessions])
print([(fill.side, fill.quantity, fill.price) for fill in run.fills])
print([(order.side, order.quantity) for order in run.expired_orders])
```

| Date | At the open | Closing equity | Decision at the close |
| --- | --- | ---: | --- |
| Mar 1 | No pending order | ₹1,000 | Queue a buy of 5 A at 50% target weight |
| Mar 4 | Buy 5 at ₹100 | ₹1,050 | Queue an exit at the next open |
| Mar 5 | Sell 5 at ₹120 | ₹1,100 | A new buy of 12 at the ₹90 close expires |

The example has two fills. A real strategy, official calendar and organizer
execution rules remain outside this local example.

## Trade ledger and result files

`run.daily` returns immutable dated snapshots with cash, positions, marks,
market value, equity, daily return and cumulative P&L. `run.config` records the
settings used by the engine. For a parameterized strategy, pass a stable
`strategy_id` including its version and settings to `run_backtest`. The default
is the factory's qualified name. The engine cannot infer hidden strategy state.

Continue the three-session example above to save and reload a run. The
`backtester/runs/` directory is ignored by Git. Choose a new directory
each time. [export_run](export.py) raises `FileExistsError` if
the destination already exists, even if empty. The manifest is written after
all three tables. Treat a missing or unreadable manifest as an incomplete run.

```python
import csv
import json
from pathlib import Path
from backtester.export import export_run

folder = export_run(run, Path("backtester/runs/three-session-01"))
with (folder / "daily.csv").open(encoding="utf-8", newline="") as source:
    print([D(row["equity"]) for row in csv.DictReader(source)])
with (folder / "ledger.csv").open(encoding="utf-8", newline="") as source:
    print([row["status"] for row in csv.DictReader(source)])
print(json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["total_fees"])
```

The example reloads ₹1,000, ₹1,050 and ₹1,100. The two fills and one expired
buy appear in that order. Total fees are zero.

| File | Contents |
| --- | --- |
| `daily.csv` | One row per observed close with cash, market value, equity, fractional return, daily and cumulative P&L, and that session's fees. |
| `positions.csv` | One row per open ticker at each close, sorted by date and ticker. Includes whole shares, mark date, close and market value. Cash-only dates have no rows. |
| `ledger.csv` | One outcome per order, in execution order followed by final expiries. Includes decision, attempt and fill dates and phases, order ID, ticker, side, requested quantity, execution price, fee, status and reason. |
| `manifest.json` | Schema version, input SHA-256, engine configuration, assumptions, session count and total fees in virtual INR. |

Times use dates and market phases. A decision occurs at `close` and an
attempt at the next `open`. Only `filled` orders have a fill date, fill phase
and price. A `rejected` order retains its attempted open. An `expired` order
has no attempt. Both carry a reason, zero fee and no balance change.
When there are no orders, the ledger still has its header.

**Precision and replay.** Files use UTF-8 and LF. Decimal text preserves the
engine's values without additional rounding. Read it with `Decimal`. A blank
return means a zero base. The [independent replay](tests/test_reconciliation.py)
uses 100-digit arithmetic and zero tolerance for cash, quantities, marks,
equity, P&L and fees. Only returns permit relative error up to `1e-63`
because division rounds to 64 significant digits. Zero returns must match exactly.

**Input identity.** `run.input_sha256` hashes the ordered parsed bars as they
are consumed, independent of CSV line endings and file paths. Each bar is one
compact UTF-8 JSON array of seven strings in loader column order followed by
LF. Dates use ISO format. Decimal strings preserve scale and use uppercase E
when exponential. No source header, wall-clock time or output path enters the
hash. To compare raw files byte for byte, compute separate file hashes.

## Load prices

```python
from backtester.data_loader import load_prices

bars = load_prices("backtester/tests/fixtures/missing_bar.csv")
```

Use UTF-8 CSV with this exact header and column order.

```csv
date,ticker,open,high,low,close,volume
```

`load_prices(path)` returns a list of immutable `PriceBar` records sorted by date,
then ticker. It trims surrounding spaces from values and preserves ticker case.

- Dates must be real calendar dates in `YYYY-MM-DD` form. Tickers cannot be blank.
- All four prices must be positive and finite. Both open and close must lie
  between low and high, inclusive. Prices are read directly as `Decimal` without
  rounding, currency conversion or adjustment.
- Volume is a finite, nonnegative `Decimal`. Values like `0`, `866378.0` and `1.5`
  retain their precision. The seven-column input excludes `adj_close`.
- Each date and ticker pair must be unique. A missing bar stays absent. In the
  example, only AAA has a row on 2024-02-29. No prices are filled in.

Invalid input raises `ValueError` with the original CSV row and reason, counting
the header as row 1. The source file is opened read-only.
See the [interface checklist](INTERFACE_CHECKLIST.md) for pending team decisions.

## Decision-time history

Pass the date-ordered output of `load_prices` to `decision_contexts`. Give a
callback only the resulting `DecisionContext`. The local clock is a session
date plus a phase. The default `"close"` means the whole session has closed.

```python
from backtester.data_loader import load_prices
from backtester.history import decision_contexts

def observe(context):
    recent = context.history.trailing("BBB", 2)
    print(context.clock, context.eligible_symbols, [bar.close for bar in recent])

bars = load_prices("backtester/tests/fixtures/decision_history.csv")
for context in decision_contexts(bars, lookback=2):
    observe(context)
```

| Session | Visible at `phase="open"` | Visible at `phase="close"` |
| --- | --- | --- |
| 2024-02-28 | No bars | BBB closes at 11 |
| 2024-02-29 | BBB through Feb 28 | BBB through Feb 29 |
| 2024-03-01 | BBB through Feb 29 | AAA first appears and BBB retains Feb 29 and Mar 1 |

The local open view withholds the entire current bar, including its opening
price. A symbol stays eligible after its first completed observation, even
across gaps. Eligibility here only means that historical data is known.

Both `lookback` and the requested count must be positive integers. History
returns the most recent available bars up to both limits, oldest first.
Unknown symbols return an empty tuple. Missing sessions are never filled.
The iterator keeps bounded windows per symbol and reuses unchanged tuples.
Saved snapshots contain only immutable observed data, with no link to the
input iterator, future sessions or mutable engine state.

## Next-session execution

The [Task 07 policy](execution.py) prices one whole-share `CloseOrder` from
one `OpeningEvent`. The caller supplies the current market session and the
immediately preceding **market** session, even if that ticker missed a bar.
The decision date must equal the previous session and precede the opening.
Use the actual session calendar, including holidays and special sessions.
The function never generates dates or sees a daily close.

Pass `open_price=None` when the symbol is missing at the eligible open.
This returns a `Rejection` with a reason. A later session cannot revive that
order. Pass `event=None` if no opening event exists. Never use a stale mark.

```python
from datetime import date
from decimal import Decimal
from backtester.execution import CloseOrder, OpeningEvent, Rejection, execute_at_open

friday = date(2024, 3, 8)
monday = date(2024, 3, 11)
event = OpeningEvent(friday, monday, "AAA", Decimal("100"))
for side in ("BUY", "SELL"):
    order = CloseOrder("O-" + side, friday, "AAA", side, 3)
    result = execute_at_open(order, event, slippage_bps=10, fee_bps=25)
    if isinstance(result, Rejection):
        print(result.reason)
    else:
        print(side, f"{result.price:.2f}", f"{result.fee:.5f}")
# BUY 100.10 0.75075
# SELL 99.90 0.74925
```

These are independent synthetic examples. Both cost inputs are required per
execution. Use integer or `Decimal` basis points from 0 up to but excluding
10,000. One basis point is 0.01%. A buy adds slippage to the open and a sell
subtracts it. The fee is `executed price × shares × fee_bps / 10000`.
Only the example display rounds. The policy rejects invalid inputs and
inexact arithmetic under the portfolio's 64-digit Decimal precision.

A successful result is a [Fill](portfolio.py) with the order ID as its stable
fill ID. Retain the event date separately. Only `Portfolio.apply_fill` checks
balances and settles it. This local policy assumes a full fill at a valid
positive open, with no volume filter, partial fills or tick rounding.
Official timing, cost and missing-bar rules remain [open](INTERFACE_CHECKLIST.md).

## Cash and shares

The local portfolio starts with virtual cash and no shares. Supply cash,
executed price per share and total fee per fill as **Decimal rupees**.
Construct decimals from text. The portfolio rejects integer paise and floats.
It uses 64 significant digits and rejects inexact arithmetic before updating
balances. It preserves sub-paise prices and has no exchange unit conversion.

```python
from decimal import Decimal
from backtester.portfolio import Fill, Portfolio

portfolio = Portfolio(Decimal("1000"))
portfolio.apply_fill(Fill("F001", "AAA", "BUY", 5, Decimal("100"), Decimal("2")))
portfolio.apply_fill(Fill("F002", "AAA", "SELL", 5, Decimal("120"), Decimal("2")))
print(portfolio.cash, dict(portfolio.positions))  # 1096 {}
```

- Only pass completed executions to `apply_fill`. The caller supplies the price,
  fee and a deterministic ID such as `F001` from the execution sequence. Replays
  must use the same ID. Separate executions need different IDs even for identical terms.
- Buys debit quantity times price plus the fee. Sells credit proceeds less the
  fee. Cash must remain nonnegative, and sales cannot exceed the shares held
  in that ticker. Quantities are positive whole shares, independent of CSV volume.
- `positions` is a read-only snapshot of open quantities. A closed ticker has
  zero shares and disappears from the snapshot. `fills` returns accepted fills
  in execution order. Rejections leave balances, holdings and used IDs unchanged.

## Daily valuation

Call `value_portfolio` at each observed close after applying only the fills
known by then. Fills have no timestamps, so the caller controls their timing.
Pass the previous snapshot from the same run for every day after the first.
The example below buys five shares at ₹10 and uses the synthetic AAA closes
of ₹11, ₹12 and ₹13. Equity progresses from ₹1,005 to ₹1,010 to ₹1,015.

```python
from decimal import Decimal
from backtester.data_loader import load_prices
from backtester.history import decision_contexts
from backtester.portfolio import Fill, Portfolio
from backtester.valuation import value_portfolio

portfolio = Portfolio(Decimal("1000"))
portfolio.apply_fill(Fill("F001", "AAA", "BUY", 5, Decimal("10"), Decimal("0")))
bars = load_prices("backtester/tests/fixtures/missing_bar.csv")
previous = None
for context in decision_contexts(bars, lookback=1):
    previous = value_portfolio(portfolio, context, previous=previous)
    print(previous.date, previous.equity, previous.cumulative_pnl, previous.daily_return)
```

Each immutable `DailySnapshot` stores cash and dated marks for open positions.
Market value sums quantity times close across holdings. Equity adds cash to
that value. Cash already reflects all fees. With no deposits or withdrawals,
cumulative P&L equals equity minus starting cash.

The simple return is the equity change divided by previous equity. The first
period uses starting cash as its base. A zero base yields `None` (undefined).
Returns are fractions (`0.05` means 5%) and division may round to 64 significant
digits. If dates are skipped the return spans the gap.

By default a held ticker without today's close raises `MissingValuationError`.
Opt in with `allow_stale=True` to value it using its latest known earlier close.
Check `snapshot.stale_symbols` and each position's `mark_date`. There is no age
limit in this local mode. Stale marks are for reporting only and cannot establish
tradability. A future close or a missing history still raises an error.

## Position sizing and rebalancing

At the close, pass a strategy decision to [plan_rebalance](rebalance.py).
The local adapter accepts one complete long-only target per session.

| Decision | Meaning |
| --- | --- |
| `None` | Keep positions unchanged and submit no orders. |
| `{}` or all zero weights | Target cash and sell every holding. |
| `{"A": 0.6}` | Target 60% of equity in A and zero in every other holding. Leave the balance in cash. |

Use fractions as `Decimal`, integers or floats (converted through their decimal
text). Every supplied ticker must already be known, even at zero weight.
Weights must be finite, nonnegative and sum to at most one. Invalid targets
raise before any trade. Held symbols and positive targets require that day's
close. Stale marks cannot size a rebalance.

The planner values existing holdings at the decision close and adds cash.
For each symbol it floors `equity × weight / close` to whole shares and
subtracts current shares. Zero changes produce no order. IDs use the decision
date and ticker, so submit only one plan per close for a given portfolio.

At the next market open, `execute_rebalance` takes actual session dates and
opening prices. It applies successful sells first, then buys, in ticker order
within each side. Each `OrderResult` pairs the order with a settled `Fill`
or a `Rejection`. The portfolio changes only for accepted fills. A missing
open rejects that order. If a buy including slippage and fees exceeds the
remaining cash, reject the **whole buy** and continue. No resizing, borrowing
or retries. A lower open never increases the planned share count.

```python
from datetime import date
from decimal import Decimal as D
from backtester.data_loader import PriceBar
from backtester.history import decision_contexts
from backtester.portfolio import Portfolio
from backtester.rebalance import execute_rebalance, plan_rebalance

day = date(2024, 3, 1)
bars = [PriceBar(day, ticker, p, p, p, p, D("100"))
        for ticker, p in [("A", D("100")), ("B", D("50"))]]
close = next(decision_contexts(bars, lookback=1))
portfolio = Portfolio(D("1000"))
orders = plan_rebalance(portfolio, close, {"A": 0.5, "B": 0.5})
print([(o.ticker, o.quantity) for o in orders])  # [('A', 5), ('B', 10)]

results = execute_rebalance(
    portfolio, orders, previous_session=day, session=date(2024, 3, 4),
    opens={"A": D("110"), "B": D("50")}, slippage_bps=0, fee_bps=0,
)
print(results[1].outcome)  # Rejection(reason='insufficient cash including fee')
print(portfolio.cash, dict(portfolio.positions))  # 450 {'A': 5}
```

## Look-ahead regression checks

The [Task 11 tests](tests/test_lookahead.py) run a deterministic test strategy
on [seven synthetic sessions](tests/fixtures/lookahead.csv). It waits for
three actual observations and targets 50% in each of up to two tickers with
three rising closes. A ticker needs a fresh bar to receive a target.

Through the **2024-03-15 close**, the full run must agree with both a truncated
run and a run with later prices multiplied by 1,000,000 for A and divided by
1,000,000 for B. The latter also introduces FUTURE on March 18. The checks
compare the callback's visible symbols, OHLCV windows and target decisions,
every queued order, opening fills and rejections, the complete closing
snapshots and the exported ledger through the cutoff.

The four-share sell queued on March 15 remains part of the comparison. Only
its verified `expired` ledger row is removed from the shorter run because
truncation removes the next open. In the full run those shares sell at ₹95
on March 18. B's missing-open rejection on March 14 must remain in both runs.

A separate pair of runs changes only A's March 14 close from ₹110 to ₹70.
The five-share opening fill must stay identical, including costs. By the
close, equity falls by ₹200 and the strategy changes its target. A test-only
negative control replaces the ₹100 fill with ₹110 in a copy of the results.
It passes only if the comparison catches that specific opening discrepancy.

Member 3 can compare the [saved pytest output](tests/evidence/task11-pytest.txt)
with the offline commands below. The checks cover these synthetic cases
under the local session and missing-bar rules.

## PowerShell setup

Run from the repository root. This machine has Python 3.14.0 at the path below.
Using the executable directly avoids Windows app aliases. On another machine,
set `$Python` to the installed interpreter's path.

For a fresh setup, create the ignored virtual environment and install pytest
there. The install needs package access. Skip setup if this environment is ready.

```powershell
$Python = Join-Path $HOME 'AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $Python --version
& $Python -m venv .\backtester\.venv
$TestPython = '.\backtester\.venv\Scripts\python.exe'
& $TestPython -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: pytest
```

## Offline checks

Run these from the repository root to check the backtester. For the combined
suite, follow the [shared setup](../README.md#run-tests) with data dependencies.

```powershell
$TestPython = '.\backtester\.venv\Scripts\python.exe'
& $TestPython --version
& $TestPython -B -m pytest --version
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_smoke.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_data_loader.py
& $TestPython -B -m pytest -p no:cacheprovider -v backtester/tests/test_history.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_portfolio.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_valuation.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_execution.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_rebalance.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_engine.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_export.py backtester/tests/test_reconciliation.py
& $TestPython -B -m pytest -p no:cacheprovider -v --no-header --color=no backtester/tests/test_lookahead.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_runner.py
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests
& $TestPython -B -c "import backtester; print(backtester.__file__)"
```

The smoke test derives the expected path from the test file's location. The
printed path should point to this checkout's `backtester\__init__.py`.

Verified locally with pytest 9.2.0. The backtester has no third-party runtime dependencies.
