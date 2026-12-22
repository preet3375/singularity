# Task 06 · Member 2 data review

**Integration on hold** · [Issue log for Member 1](ISSUES.md) · [Personal worksheet](WORKSHEET.md)

Review target: local tracking ref `origin/member1` at
`b87d7968006aa9f300e6fe6d0524ab631c30c961`, 15 Dec 2021 through 16 Dec 2026.
No network refresh of Git refs. This is a fixed snapshot, not a statement about
a newer export. The task uses Python only. No organizer or AI policy was found
in the reviewed repository materials. Review tolerances are local proposals.

## Reproducible checklist

Checks below record the assistant's work. They do not constitute Member 2 sign-off.

- [x] Read `data/README.md`, pipeline code, tests, ticker list and seven supplied
  `data/processed/flags.csv` records. No separate original validation log,
  NSE bhavcopies or corporate-action input table were included in this revision.
- [x] Replay the documented build on the 65 stored raw stock files in an isolated
  workspace. Seven pipeline tests passed. Both CSVs reproduce byte for byte
  on this machine. Compare hashes and environment in [rebuild.json](rebuild.json).
- [x] Try the published CSV directly with [the actual loader](../../data_loader.py).
  **Failed on header row 1.** Test a temporary seven-column copy omitting only
  `adj_close`. All 80,404 rows load with zero OHLCV value differences. The original
  file remains incompatible.
- [x] Independently count date/ticker keys and validate finite positive prices,
  both bounds on open and close, and finite nonnegative volume. All 65 configured
  symbols are present, above the 50 threshold. Zero duplicate keys or invalid
  OHLCV rows. Review the 136 zero volumes separately. [Counts](results/summary.json)
- [x] Compare dates against [NSE historical index observations](https://www.nseindia.com/reports-indices-historical-index-data)
  using the 21 NIFTY 50 query windows in [sources.csv](results/sources.csv).
  Use exchange-local `EOD_TIMESTAMP`, not the UTC calendar date. Supplement
  1,241 index dates with the [2 March 2024 special session](https://nsearchives.nseindia.com/content/circulars/MSD60677.pdf).
  Check all six missing dates against EQ records for each symbol. Match internal
  dates to guard against holiday files containing earlier data. [Exceptions](results/sessions.csv)
- [x] Match all configured tickers against both sides of the [NSE symbol history](https://nsearchives.nseindia.com/content/equities/symbolchange.csv).
  [17 matches](results/symbols.csv) predate the window. No in-window old/new symbol
  matches. This test alone cannot prove uninterrupted ISIN or issuer continuity.
- [x] Recompute consecutive observed close changes using exact decimal comparisons
  with a strict absolute threshold above 20%. The same seven keys appear in the
  log, with maximum absolute return discrepancy below 1e-16. Verify both sides
  against NSE. [All seven pairs](results/moves.csv)
- [x] Sort unique date/ticker keys lexicographically and use Python 3.14
  `random.Random(606).sample(keys, 20)` without replacement. This is a sample of
  rows, so tickers may repeat. Compare raw NSE EQ OHLC and traded volume, excluding
  `adj_close`. Apply documented conversions and compute export minus comparable
  reference. Local tolerance is ₹0.005 per OHLC field, volume exact. **18 direct
  matches, one bonus-adjusted match, one open ITC discrepancy.** [Full results](results/comparisons.csv)
- [x] Check one independent bonus example before and on the ex-date. NSE raw
  RELIANCE close ₹2,655.70 ÷ 2 = ₹1,327.85 and 9,298,748 × 2 = 18,597,496 shares.
  [Export and source values](results/actions.csv) agree within tolerance. Avoid
  applying the bonus twice. [Event notice](https://nsearchives.nseindia.com/content/circulars/FAOP64621.pdf)
- [ ] Member 1 to resolve the [open issues](ISSUES.md) and provide updated evidence.
- [ ] Member 2 to personally check 20 rows, calculate one adjustment and record a decision.

## PowerShell from the shared repository root

The local review environment already exists. For a fresh checkout with Task 02's
Python environment, run this setup once. Dependencies stay under this review.
The original install was unpinned. The commands here pin the versions observed.

```powershell
$P = '.\backtester\.venv\Scripts\python.exe'
$R = '.\backtester\research\task06'
$V = '.\backtester\research\task06\.venv\Scripts\python.exe'
& $P -m venv "$R\.venv"
& $V -m pip install --disable-pip-version-check --no-cache-dir --retries 1 pandas==3.1.2 yfinance==1.9.0 pytest==9.2.0
```

Set the same three variables in a fresh shell. Run in order, stopping on errors.
Only `fetch.py` needs internet on an empty cache. It downloads public exchange
files into ignored `work/nse`. Cached responses are reused. Keep the original
[URL and SHA-256 manifest](results/sources.csv) for comparisons with future runs.

```powershell
& $P -B "$R\source.py"
& $V -B "$R\rebuild.py"
& $P -B "$R\fetch.py"
& $P -B "$R\audit.py"
& $P -B "$R\check_review.py" -v
& $P -B -m pytest -p no:cacheprovider -q
```

`source.py` reads a Git archive of the fixed data tree into ignored
`work/.source`. It checks existing files before reuse. `rebuild.py` creates
a fresh temporary copy of the code and tests without prior outputs. It runs
`python -B -m pytest -q -p no:cacheprovider data/tests` and executes the
`python -m data.build_all` entry point via `runpy`. Only the Yahoo download
call is replaced in memory with the stored raw frames using round-trip parsing.
The pipeline writes to the disposable copy only. This verifies the archived
inputs through the original cleaning, adjustment, SQLite, export and validation
steps. It does not independently reproduce a live rolling download.
The incremental updater was not run on this historical review.

`audit.py` rewrites generated files in `results/` and the temporary projection.
`rebuild.py` refreshes its JSON log. Neither modifies personal worksheet entries.
`check_review.py` tests the sample, numeric boundary, real bonus and synthetic
five-for-one control. Keep the source cache for offline replay. On another
machine compare parsed records as well as hashes because line endings may differ.
