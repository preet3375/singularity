# Singularity validation log

Append evidence for each scoped PR and collect signed decisions at each
checkpoint. The builder records what they ran. The independent validator
records what they personally checked, including failures and retests.
Keep earlier entries when results change.

## Entry template

Copy this block under the relevant week. Use the tested code revision and
link the PR when available. Sign only your own review on its actual date.

```markdown
### Task NN — short title

- Date, component, author, tested commit and PR — ...
- Change and README link — ...
- Inputs and assumptions — fixture or dataset revision, settings, seed if relevant
- Checks — exact commands, expected result, observed result and counts
- Issues and evidence — links, limitations, fixes and retest results
- Independent review — pending @validator
  Reviewer adds tested revision, independent check, result, decision, name and date.
```

For an audit bug, link its issue, fix PR and retest. For a data flag, record
date, ticker, check and action in the detailed log, then link it here.

## Week 1 submission integration

Automated checks on 2026-12-30, local `week1-submission` based on `6830c64`.
The [submission guide for this repository](submission/README.md) links the
two contract drafts checked at Starter Pack revision `077be06`.

- Python 3.14 on Windows, `python -m pytest -q` passed 411 tests, including
  49 submission checks. `python -m pytest -q exchange/validation/check_week1.py`
  passed 5 additional checks.
- The strategy and fractional backtester processed 59,862 historical records
  over 1,243 dates. The maximum daily allocation was 90%. All equity values
  were finite with initial cash 1,000,000 and proportional cost 0.001.
- `python submission/package.py --preview` created and checked a data-free
  source ZIP. Its extracted Dockerfile built on Linux with Python 3.11.
  Offline tests passed with 2 CPUs and 4 GB, four concurrent clients and
  ten local sessions. An additional 6,000-step session passed.
- The team confirmed the registered ID `mossad` for the final archive.
  Independent review and official portal evaluation are pending.

## Week 1 retrospective

Recorded **2026-12-27** against `main` at `e949752`. These checks were rerun
after the merges. The approval links below are historical GitHub reviews.
The checkpoint signatures remain open.

| Scope | PR and reviewed commit | Recorded GitHub approval | Assigned validator |
| --- | --- | --- | --- |
| Exchange setup | [#2](https://github.com/preet3375/singularity/pull/2) · `fdc1d51` | [Preet](https://github.com/preet3375/singularity/pull/2#pullrequestreview-6385271805) | Chintan |
| Backtester setup | [#3](https://github.com/preet3375/singularity/pull/3) · `76141d2` | [Divit](https://github.com/preet3375/singularity/pull/3#pullrequestreview-6390453702) | Divit |
| Exchange engine | [#4](https://github.com/preet3375/singularity/pull/4) · `91dc4d0` | [Preet](https://github.com/preet3375/singularity/pull/4#pullrequestreview-6390494126) | Chintan |
| Data pipeline | [#5](https://github.com/preet3375/singularity/pull/5) · `f7bfaa2` | [Preet](https://github.com/preet3375/singularity/pull/5#pullrequestreview-6430725896) | Preet |
| Data fixes by Preet | [#6](https://github.com/preet3375/singularity/pull/6) · `67d95b2` | [Divit](https://github.com/preet3375/singularity/pull/6#pullrequestreview-6475654842) | Preet authored this change. Keep independent review by another member. |
| Backtester and data review | [#7](https://github.com/preet3375/singularity/pull/7) · `a8b1f9b` | [Divit](https://github.com/preet3375/singularity/pull/7#pullrequestreview-6475659896) | Divit for engine, Chintan for research |

### Local rerun

From the repository root with Python 3.14.0 and pytest 9.2.0 in the existing
Task 06 environment. A fresh environment can use the [shared setup](README.md#run-tests).

```powershell
$P = '.\backtester\research\task06\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& $P -B -m pytest -p no:cacheprovider -q exchange/tests
& $P -B -m pytest -p no:cacheprovider -q data/tests
& $P -m pytest -q
& $P -B backtester/research/task06/check_review.py -v
& $P -B -c "from backtester.data_loader import load_prices; b=load_prices('data/processed/prices.csv'); print(len(b),len({x.ticker for x in b}),len({x.date for x in b}),b[0].date,b[-1].date)"
```

All **216** discovered tests passed. The separate four archived review checks
passed using the local Task 06 cache. They cover the older sample only.

### Week 1 data

- [Data pipeline](data/README.md) · Chintan, with follow-up changes by Preet.
  **18 tests passed** for parsing, cleaning, adjustment, reconciliation,
  universe selection, validation and daily updates.
- The [archived review](backtester/research/task06/README.md) tested `b87d796`
  with 65 tickers. Its sample had 18 direct matches, one bonus-adjusted
  match and an unresolved ITC difference. Preserve the [findings](backtester/research/task06/ISSUES.md)
  with that revision.
- At `e949752` the unchanged loader accepted the seven-column export directly.
  **59,762 rows, 50 tickers, 1,241 observed dates**, 2021-12-20 through
  2026-12-18. Tickers matched `data/tickers.txt`. No duplicate keys,
  invalid OHLCV or zero volumes were found.
- [Flags](data/processed/flags.csv) include 340 weekend rows, 46 gap flags
  and two large moves. Both move keys matched a recalculation. The
  [actions file](data/processed/prices.actions.csv) contains only a header.
  These results leave session completeness and adjustment history open.
- **Pending Preet** for Member 1's work. Complete the [current worksheet](research/WEEK1_DATA_REVIEW.md),
  including the rebuild, flag dispositions, 20 independent comparisons and
  one real hand calculation. **Pending independent confirmation** of the
  checks on Preet's own changes in #6. Record the reviewer and scope here.

### Week 1 backtester

- [Tasks 01–05](backtester/README.md) · Preet · **105 tests passed** for
  package setup, strict loading, decision-time visibility, accounting and
  close valuation. Execution timing and costs remain [provisional](backtester/INTERFACE_CHECKLIST.md).
- **Pending Divit** for the dated engine checkpoint entry. Include one
  independent case, such as checking that an open decision sees no same-day close.
- **Pending Chintan** for the research evidence in Task 06. Record any
  corrections separately from Preet's review of the data.

### Week 1 exchange

- [Exchange](exchange/README.md) · Divit · **93 tests passed** for models,
  the order book, matching, settlement, the public interface and integration.
- **Pending Chintan** for the assigned exchange review. Check price-time
  priority and balances after a partial fill and cancellation. Record the
  revision, observed outcome, decision, name and date.

### Week 1 checkpoint

Open. No remote checkpoint tag was found on 2026-12-27. Confirm the actual
submitted revision with the team before tagging. [Bots](bots/README.md) are
planned and have no implementation results in this checkpoint.

### Member 2 Week 1 follow-up

**29 December 2026 · Preet Patel's scope ·   checks.**
The earlier log above records the state on 27 December. This entry records
the new evidence without assigning anyone a signature.

- **Guide 01** — [Program and run instructions](backtester/guide01/README.md),
  [stock output](backtester/guide01/actual.txt) and
  [practice checks](backtester/guide01/VALIDATION.md). Working tree based on
  `167ba70`, Python 3.14.0. All five practice lines match. Cases A–E and the
  additional input and accounting checks passed. The provisional ICICIBANK
  replay ends at ₹9,899.41. Confirm the Week 0 ticker. Divit still needs to
  record independent predictions, observations and his signed decision.
- **Chintan's data pipeline** — [Detailed audit](research/WEEK1_DATA_REVIEW.md)
  of `167ba70`, data tree `78dbe2e`. **Hold for correction and retest.**
  All 20 sampled rows agree numerically with NSE. One sample and three weekend
  records use BE. The [rights issue](research/results/week1/rights.csv)
  affects seven THANGAMAYL sessions. A separate 14-event ledger resolves
  [37 replay differences](research/results/week1/reconciled.csv). All 388
  flags have [recorded dispositions](research/results/week1/flags.csv).
  See the audit for commands, tolerance, sources and required follow-up.
- **Review status** — Preet's personal decision on Chintan's work remains
  unsigned. Chintan reviews the research evidence. A separate reviewer must
  verify Preet's data fixes in #6. No exchange review or checkpoint tag is
  implied by this entry.

From the repository root in the configured environment, the first command
passed 20 tests, included in the second command's 347 passes. The final
command passed four separate checks on the older archived sample.

```powershell
python -B -m pytest -p no:cacheprovider -q backtester/tests/test_guide01.py
python -B -m pytest -p no:cacheprovider -q
python -B backtester/research/task06/check_review.py -v
```

### Week 1 QE follow-up · 2026-12-29

- Divit Sambodhi, Member 3 ·   working tree on `week1-qe` based
  on `df793db`. [Guide 02](exchange/guide02/README.md) adds market orders
  and global exercise IDs. [Builder evidence](exchange/guide02/VALIDATION.md)
  covers eight matching fixtures and 5,000 generated events. Chintan's
  independent decision and Divit's handwritten worksheet remain open.
- [Member 3 automated review](exchange/validation/README.md) covers Preet's
  merged #15 at `1fa1acd` and #6 at `67d95b2`. The five-day baseline
  matched all lines and the stock run ended at ₹9,899.41. Divit's personal
  predictions, calculator work, dated decisions and signatures remain open.

## Week 2

### Task 07 — Fill timing, fees and slippage

- **Date and scope** — 2026-12-27, backtester, Member 2 (Preet Patel).
    implementation, tests and documentation. Tested uncommitted
  changes on top of `089dc99`. Task commit and PR pending.
- **Change** — [Next-session execution](backtester/README.md#next-session-execution)
  returns one simulated fill or a reason for rejection. It leaves settlement
  to the portfolio.
- **Inputs and assumptions** — Synthetic opens, `single_ticker.csv` and
  `missing_bar.csv`. The caller supplies adjacent market sessions. A missing
  open expires the order. Full whole-share fills use Decimal INR, adverse
  slippage and a separate fee on executed notional. No real orders.
- **Checks** — Python 3.14.0, from the repository root. Expected all checks
  to pass. The [execution tests](backtester/tests/test_execution.py) passed
  **39/39**, backtester **144/144** and repository **255/255** (nested counts).

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests/test_execution.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual calculation and example rerun** — ₹100 × 10 / 10,000 gives ₹0.10
  slippage. For three shares, BUY at ₹100.10 gives ₹300.30 gross and SELL
  at ₹99.90 gives ₹299.70 gross. At 25 bps, dividing each gross by 400 gives
  fees of ₹0.75075 and ₹0.74925. Running the README example printed both
  expected prices and fees. The automated test changed the same day's close
  from ₹90 to ₹115 with identical results. A separate local arithmetic check
  using Python fractions matched all 216 combinations of side, open, size,
  slippage and fee rate.
- **Open issues** — Organizer AI permissions, session calendar, execution
  timing, expiry, liquidity rules, costs and tick rounding remain unconfirmed.
  This local policy trusts the supplied market dates and rejects precision
  loss at 64 significant digits. It does not verify exchange calendars.
- **Independent review** — Pending @divitsambodhi. Please record the tested
  revision, your own check, outcome, decision, name and actual review date.

### Task 08 — Position sizing and rebalancing

- **Date and scope** — 2026-12-27, backtester, Member 2 (Preet Patel).
    code, tests and documentation. Tested implementation
  `d2d6b8d` on Task 07 base `0ddbf5e`. PR pending.
- **Change** — [Position sizing and rebalancing](backtester/README.md#position-sizing-and-rebalancing)
  converts a complete target into whole-share deltas using current close equity
  and prices. `None` skips trading. An empty mapping targets all cash.
- **Inputs and assumptions** — Synthetic bars and virtual INR. One long-only
  decision per close. At the next supplied market open, settle sells before
  buys in ticker order. Reject an unaffordable buy in full and continue.
  Missing or rejected sales contribute no cash.
- **Checks** — Python 3.14.0 from the repository root. Expected no failures.
  [Task 08](backtester/tests/test_rebalance.py) passed **27/27**, backtester
  **171/171**, full repository **282/282**. Counts overlap.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests/test_rebalance.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual calculation and README rerun** — ₹1,000 split equally gives
  ₹500 / ₹100 = 5 A and ₹500 / ₹50 = 10 B. With zero costs, A opening
  at ₹110 uses ₹550. B needs ₹500 and only ₹450 remains. The example
  printed the expected orders, an insufficient-cash rejection for B
  and ₹450 cash with 5 A. The fee boundary test also settled 10 A at
  ₹100.10 plus ₹2.5025 in fees from ₹1,003.5025, leaving exactly zero.
- **Open issues** — The strategy contract, eligible universe, session calendar,
  missing-price policy, rounding, fees, gap handling and organizer AI rules
  remain unconfirmed. The prototype requires current marks for held symbols
  and positive targets and relies on the caller for adjacent market dates.
- **Independent review** — Pending @divitsambodhi. Record the revision,
  independent example, actual result, decision, reviewer and review date.

### Task 09 — Chronological backtest loop

- **Date and scope** — 2026-12-27, backtester, Member 2 (Preet Patel).
    implementation, tests and documentation. Tested code
  `776b213` on Task 08 base `0e17e71`. PR pending.
- **Change** — [Chronological backtest](backtester/README.md#chronological-backtest)
  creates a new portfolio and calls a strategy factory once per run. Each
  session attempts prior orders at the open, marks holdings at the close,
  then calls the strategy with bounded history and queues new orders.
  Final orders expire separately from opening fills and rejections.
- **Inputs and assumptions** — Scripted decisions on synthetic daily bars,
  ₹1,000 virtual cash, two observations per ticker and zero costs for the
  acceptance example. A separate test uses 10 bps slippage and 25 bps fees.
- **Checks** — Python 3.14.0 from the repository root. Expected all checks
  to pass. [Engine tests](backtester/tests/test_engine.py) passed **14/14**,
  backtester **185/185** and full repository **296/296**. Counts overlap.
  Tests include no trades, repeat runs, bounded history, missing bars,
  mixed opening outcomes and end-of-run expiry.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests/test_engine.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual calculation and [example](backtester/README.md#three-session-example) rerun**
  — The first close queues 5 shares and leaves equity at ₹1,000. Buying 5 at
  ₹100 leaves ₹500 cash. The ₹110 close gives ₹500 + ₹550 = ₹1,050.
  Selling 5 at the third open for ₹120 gives ₹500 + ₹600 = ₹1,100.
  The example printed these three equity values and exactly two fills.
  The final ₹90 close queued 12 shares, all expired without a fill.
- **Open issues** — The local loop assumes the supplied dates include all
  market sessions. A missing held close stops the run. The factory must
  create independent strategy state. The official interface, calendar,
  timing, costs, missing-price rules and AI permissions remain unconfirmed.
- **Independent review** — Pending @divitsambodhi. Record the revision,
  independent calculation, observed result, decision, name and review date.

### Task 10 — Trade ledger and result files

- **Date and scope** — 2026-12-28, backtester, Member 2 (Preet Patel).
    code, tests and documentation. Tested implementation
  `2bc0935` on Task 09 base `09e8fe4`. PR pending.
- **Change** — [Run results and export](backtester/README.md#trade-ledger-and-result-files)
  preserve the engine settings and streamed input hash. A new directory
  receives daily balances, positions, order outcomes and a JSON manifest.
- **Inputs and assumptions** — Scripted three-session bars, virtual ₹1,000,
  lookback 2, zero costs for the acceptance example. Times use date plus
  open or close. The hash covers the ordered parsed bars. Generated sample
  files stay local under `backtester/runs/`.
- **Checks** — Python 3.14.0 from the repository root. Expected all checks
  to pass. [Export](backtester/tests/test_export.py) and
  [independent replay](backtester/tests/test_reconciliation.py) **8/8**,
  backtester **193/193**, full repository **304/304**. Counts overlap.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests/test_export.py backtester/tests/test_reconciliation.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual check** — Ran the README example and reloaded the saved files.
  The first ₹1,000 close was unchanged. Buying five at ₹100 left ₹500.
  The ₹110 mark added ₹550 for ₹1,050 equity. Selling five at ₹120 gave
  ₹1,100 cash and no holdings. The ledger showed two fills and an expired
  12-share buy. Total fees were zero.
- **Reconciliation** — Starting only from the manifest and CSVs, the test
  replayed filled orders with separate arithmetic. Cash, quantities, marked
  values, equity, P&L and fees matched exactly. Fractional returns used
  `1e-63` relative tolerance for 64-digit division. With 10 bps slippage
  and 25 bps fees the replay ended at ₹1,096.15025 with ₹2.74975 in fees.
  A rejected buy left ₹475 and five shares unchanged. A no-trade ledger
  retained its header. Repeated exports were byte-identical and an existing
  directory was refused without modifying its files.
- **Open issues** — Local schema, precision, calendar, timing, costs and
  organizer AI rules remain unconfirmed. Strategy parameters must be
  identified by the caller when the factory name alone is ambiguous.
- **Independent review** — Pending @divitsambodhi. Record the tested revision,
  independent replay, result, decision, name and actual review date.

### Task 11 — Look-ahead and regression tests

- **Date and scope** — 2026-12-28, backtester, Member 2 (Preet Patel).
    tests and documentation. Tested revision `62e65a9` on
  Task 10 base `a5411d3`. PR pending.
- **Change** — [Look-ahead checks](backtester/README.md#look-ahead-regression-checks)
  compare callback history and targets, orders, opening outcomes, holdings,
  cash, equity and exported ledger events through the March 15 close.
- **Inputs and assumptions** — [Synthetic CSV](backtester/tests/fixtures/lookahead.csv),
  seven sessions, ₹1,000 virtual cash, three observations of warm-up.
  Compared the base with its five-session prefix and with later OHLC
  multiplied by 1,000,000 for A and 0.000001 for B. FUTURE first appeared
  on March 18. A separate close edit ran at zero costs and at 10 bps
  slippage with 25 bps fees.
- **Checks** — Python 3.14.0, pytest 9.2.0, from the repository root.
  Expected all overlapping events to agree and the deliberately wrong fill
  to trigger an assertion. [Actual pytest output](backtester/tests/evidence/task11-pytest.txt)
  records **7/7** [Task 11 cases](backtester/tests/test_lookahead.py),
  **200/200** backtester tests and **311/311** repository tests. Counts overlap.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -v --no-header --color=no backtester/tests/test_lookahead.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual check** — At zero costs, five A at the ₹100 open left ₹500.
  Changing the March 14 close from ₹110 to ₹70 kept the buy identical
  and moved closing equity from ₹1,050 to ₹850 as expected. B's missing
  open produced one rejection. A test-only copy priced the buy at ₹110,
  and the comparison caught the March 14 opening mismatch.
- **Cutoff** — At the original March 15 close, ₹620 cash plus four shares
  at ₹90 gave ₹980. All three runs queued the same four-share sell.
  Only the prefix's artificial expiry row was excluded because its input
  ends before the next open. The base sale filled at ₹95 on March 18.
  Repeating the full run after the prefix reproduced the same trace and result.
- **Limitations** — No engine defect surfaced in these cases. The synthetic
  checks assume observed sessions and the local missing-bar and timing rules.
  Official calendar, graded interface and AI policy remain unconfirmed.
- **Independent review** — Pending @divitsambodhi. Record the revision,
  your own checks, outcome, decision, name and review date.

### Task 12 — Scenario runner and runtime check

- **Date and scope** — 2026-12-28, backtester, Member 2 (Preet Patel).
    implementation, testing and documentation. Tested commit
  `0db7b14` on Task 11 base `99ae7a8`. PR pending.
- **Change** — [Local scenario runner](backtester/README.md#local-scenario-runner)
  reports JSON per case, isolates simulation state and labels each export
  with the input kind, ID and requested dates. The engine is unchanged.
- **Inputs and assumptions** — Synthetic data only. The [mixed batch](backtester/README.md#synthetic-mixed-batch)
  uses `single_ticker.csv`, ₹1,000 virtual cash, lookback 2 and zero costs.
  Each case starts without pre-range history. `equal90` targets 9,000 bps
  divided equally in whole bps across tickers observed at today's close.
  `cash` never trades.
- **Checks** — Python 3.14.0, pytest 9.2.0, PowerShell at repository root.
  Expected all tests to pass. Observed **16/16** [runner tests](backtester/tests/test_runner.py)
  in 0.76 s, **216/216** backtester tests in 2.14 s and **327/327**
  repository tests in 8.36 s. Counts overlap.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
& $P -B -m pytest -p no:cacheprovider -q backtester/tests/test_runner.py
& $P -B -m pytest -p no:cacheprovider -q backtester/tests
& .\backtester\research\task06\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
```

- **Manual check** — Ran the exact [PowerShell example](backtester/README.md#synthetic-mixed-batch).
  Expected and observed success, failure, success and exit `1`. The middle
  case reported `ValueError: start date is after end date` and created no
  directory. At the February 29 close, ₹900 / ₹10 gave 90 shares. The
  March 1 open of ₹10 left ₹100 cash. Closing equity in `trade/daily.csv`
  was ₹100 + 90 × ₹11.25 = ₹1,112.50. All three `idle` closes were ₹1,000.
- **Isolation** — The CLI test also forced a missing A close on March 1
  after a buy had settled. Both successful directories matched a clean
  batch byte for byte across the three CSVs and manifest for each case.
- **Synthetic runtime** — Ran the [benchmark and separate profile](backtester/README.md#synthetic-runtime-check)
  on Windows 11 build 26300, Intel64 Family 6 Model 186 Stepping 2,
  12 logical CPUs. Deterministic synthetic weekdays, 2020-01-06 through
  2024-10-18, no seed or holiday model. Used `equal90`, ₹1,000,000 virtual
  cash, lookback 20, 10 bps slippage and 5 bps fees. Expected 30 × 1,250
  = 37,500 rows. Observed 37,500 rows, 1,250 sessions, 35,565 fills,
  zero rejections and **1.8511693 s** for one run including loading,
  simulation and export, excluding data generation and interpreter startup.
  Logical input SHA-256 was
  `a273ba605cb06d319c3ebcc36c1e8feb348640c3d73b9b4a7e685746bed53f31`.
- **Bottlenecks and evidence** — In the separate synthetic `cProfile` replay,
  cumulative times were 3.260 s in the engine, 0.773 s loading and 0.307 s
  exporting. The engine spent 1.174 s executing rebalances and 0.918 s
  sizing them. Valuation ran twice per session, once for reporting and
  once for sizing. Nested times overlap and profiling adds overhead.
  All four output hashes matched. The generated CSV, runs, `measurement.json`
  and profile stay under ignored `backtester/runs/task12-synthetic/`.
- **Limitations** — One local timing gives no guarantee for grading.
  All 30 organizer scenarios remain hidden. Official entry point, runtime
  budget, trading calendar and AI policy remain unconfirmed.
- **Independent review** — Pending @divitsambodhi. Record the tested revision,
  independent checks, outcome, decision, name and date.


### Member 1 Week 1 — Data pipeline fixes, corporate actions & rights repair

- **Date, component, author, branch** — 2026-12-29, `data/`, Member 1 (Chintan Makvana), branch `member1` (merged `origin/main` `df793db` + `origin/member1` `42ef901`). AI-assisted implementation and testing.
- **Change and README link** — [Data pipeline README](data/README.md).
- **Fixes applied:**
  1. **Corporate-action ledger (`data/corporate_actions.csv` & `data/processed/prices.actions.csv`):** Persisted all 14 verified NSE split/bonus events (`2022–2026`) in SQLite (`applied_corporate_actions`) and `prices.actions.csv`. `build_all.py` filters `data/corporate_actions.csv` to active `tickers` and merges with `downloaded_splits`.
  2. **THANGAMAYL rights-window repair (`2025-02-01` – `2025-02-10`):** Restored the 7 pre-record-date sessions from official NSE bhavcopies (e.g. `2025-02-01` close `1819.80`, volume `17360.0`), removing Yahoo Finance's partial `1.03216705` rights scaling under the splits/bonuses-only policy.
  3. **Series eligibility (`EQ` vs `BE`/`BZ`):** `parse_bhavcopy_csv` prioritizes `EQ` and keeps `BE`/`BZ` only for trade-to-trade equity surveillance periods (`JPPOWER`, `TATAINVEST`, `TTML`), while `validate.py` (`find_non_eq_series_rows`) flags all 6 `BE` rows in `data/processed/flags.csv` as `non_eq_series`.
  4. **Pre-clean structural logging:** `validate_prices(..., pre_clean_df=...)` logs `missing_ohlc`, `price_above_zero`, `volume_not_negative`, `ohlc_bounds`, and `one_row_per_date_ticker` before `clean_prices` drops invalid rows.
  5. **Pending daily update preserved:** Retained `2026-12-22` automated daily update (`50` stocks, `59,862` rows, `2021-12-20` to `2026-12-22`, `0` nulls, `394` flags).
- **Independent review** — Pending @preet3375.

### Member 1 Week 1 — Independent validation of Divit's exchange (Guide 02)

- **Date, reviewer, target** — 2026-12-29, Chintan Makvana (Member 1), `exchange/` on `origin/main` (`df793db`). Did not modify `exchange/`.
- **Guide 02 reference baseline (`reference/book.py`):** Verified `main` (14 lines: 5 fills, 17 shares, ₹1,707 total traded value, remaining `OPEN G B 99 1`, no asks) and all 7 test folders (`empty`, `no_cross`, `fifo`, `levels`, `cancel`, `sweep`, plus `my_test`: resting sell `L A S 100 5` + incoming `M B S 0 3` -> `EXPIRE B 3`) matched `expected.txt` 8/8.
- **Divit's `exchange.Exchange` results:**
  - **Passed:** `tests/no_cross`, `tests/levels`, limit-order price-time priority, FIFO at equal prices, partial fills, resting-order execution prices, limit order leftovers, cash & share conservation, reservation & release of funds, repeated cancel rejection, and invalid inputs (`0` qty, negative price, `bool`, `float`). `exchange/tests` passed.
  - **Gaps / Recommended fixes for Divit:**
    1. **Market orders (`M`) & expiration (`EXPIRE`) not implemented:** `Exchange` only exposes `submit_limit_order`, so `main`, `tests/empty`, `tests/fifo`, `tests/sweep`, and `tests/my_test` cannot be executed as market orders. Recommend adding `submit_market_order` with immediate fill-or-expire semantics.
    2. **Cross-trader `client_order_id` reuse (`tests/cancel`):** `Exchange` scopes `client_order_id` uniqueness to `(trader_id, client_order_id)`. While same-trader reuse with different parameters raises `InvalidOrderError`, reusing an ID across different traders (`L K B 95 4` then `X K` then `L K S 98 5`) is accepted. Recommend enforcing global `order_id`/`client_order_id` uniqueness if required by Guide 02.

### Member 1 Week 1 — Review of Preet's research (PR #15)

- **Date, reviewer, target** — 2026-12-29, Chintan Makvana (Member 1), `research/WEEK1_DATA_REVIEW.md` and `research/results/week1/*` (`df793db`).
- **Independent checks:**
  - Verified `THANGAMAYL` 2:15 rights divisor arithmetic: `17 * 1904.50 / (15 * 1904.50 + 2 * 1400) = 1.03216705`, `1819.80 / 1.03216705 = 1763.08667`, `int(17360 * 1.03216705) = 17918` (exact match with `research/results/week1/rights.csv`).
  - Verified all 14 split/bonus events in `research/results/week1/actions.csv` and persisted them into `data/corporate_actions.csv` and `data/processed/prices.actions.csv`.
  - Verified `backtester.data_loader.load_prices('data/processed/prices.csv')` loads `59,862` bars, `50` tickers, `1,243` dates (`2021-12-20` to `2026-12-22`) cleanly.
