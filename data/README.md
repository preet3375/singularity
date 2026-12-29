# Singularity Data Pipeline (`data/`)

Historical and daily NSE OHLCV data collection, cleaning, corporate-action adjustment, NSE bhavcopy reconciliation, validation, and export.

## Data Sources & Snapshot Dates
- **Universe & Sectors:** Official Nifty Indices NIFTY 500 constituent list (`ind_nifty500list.csv`), saved untouched to `data/raw/nifty500_constituents.csv`.
- **Primary Price History & Daily Updates:** Yahoo Finance (`yfinance`, `.NS` suffixes) with raw per-ticker CSVs preserved in `data/raw/stocks/`.
- **Official Reconciliation & Verification:** NSE Daily Bhavcopies (both legacy `cm*bhav` and post-July-2024 UDiFF `BhavCopy_NSE_CM_*` formats) cached in `data/raw/bhavcopy/`, plus NSE Corporate Actions (`data/corporate_actions.csv`).
- **Snapshot Timeline:**
  - **Week 1 Baseline:** `2021-12-20` through `2026-12-18` (`50` stocks, `59,762` rows, `1,241` observed trading sessions).
  - **Current Branch (`member1`) Snapshot:** `2021-12-20` through `2026-12-22` (`50` stocks, `59,862` rows, preserving automated daily updates through `2026-12-22`).

## Structure
- `raw/` — Untouched raw downloads (`nifty500_constituents.csv`, `stocks/`, `bhavcopy/`, `corporate_actions/`). Never edit by hand.
- `processed/` — Generated outputs (`singularity.db`, `prices.csv`, `prices.actions.csv`, `flags.csv`, `universe_sectors.csv`).
- `tickers.txt` — Unbiased 50-stock universe sampled from NIFTY 500.
- `corporate_actions.csv` — Canonical ledger of 14 verified NSE split and bonus events (`2022–2026`).
- `select_universe.py` — Automated stratified random sampler for NIFTY 500.
- `config.py` — Paths, date range, Contract 1 schema, confirmed special-session / holiday dates, and vendor repair windows.
- `download.py`, `parse.py`, `clean.py`, `adjust.py`, `reconcile.py`, `validate.py`, `store.py` — Pipeline stages.
- `build_all.py` — One-time full historical build (with NSE bhavcopy reconciliation & split persistence).
- `update.py` — Daily incremental update entry point (with persistent corporate-action tracking).
- `tests/` — Unit and regression tests.

## Universe Selection Methodology (Stratified Random Sampling)
To avoid selection bias, the 50-stock universe is generated automatically by `data/select_universe.py`:

1. Fetch the official NIFTY 500 constituent list with `Industry` (sector) classifications.
2. Group all 500 companies by `Industry` and compute each sector's percentage share.
3. Allocate `N = 50` slots proportionally using the largest-remainder method (ties broken deterministically by sector name).
4. Sort each sector deterministically by `(Industry, Symbol)` and sample without replacement using `numpy.random.default_rng(seed=42)`.
5. No manual overrides were applied.

- **Random Seed:** `42`
- **Target Universe Size:** `50` (sector breakdown saved in `data/processed/universe_sectors.csv`).

## Corporate-Action Methodology
- **Policy (Splits & Bonuses Only):** Pre-event OHLC prices are divided by `ratio` and pre-event volumes are multiplied by `ratio`. Dividends and rights issues are **not** adjusted in OHLCV.
- **Canonical Ledger (`data/corporate_actions.csv` & `data/processed/prices.actions.csv`):** All 14 verified NSE splits and bonuses (`2022-03-14 RKFORGE` through `2026-11-30 TECHM`) are persisted in SQLite (`applied_corporate_actions`) and exported alongside `prices.csv` in `prices.actions.csv`.
- **No Double-Adjustment:** `update.py` applies new split events to stored history before upserting overlapping Yahoo bars, and checks `applied_corporate_actions` so repeated runs never double-adjust.
- **THANGAMAYL Rights-Window Repair (`2025-02-01` – `2025-02-10`):** Yahoo Finance applied a 2:15 rights factor (`1.03216705`, record date `2025-02-11`, ₹1,400) only to those 7 sessions while leaving `2025-01-31` and `2025-02-11+` unscaled (e.g. `2025-02-01` close `1763.09` vs NSE `1819.80`, volume `17918` vs NSE `17360`). `reconcile_with_bhavcopy` restores those 7 sessions from official NSE bhavcopies so the series follows the splits/bonuses-only policy continuously.
- **Fractional Adjusted Volumes (`NBCC`):** Following `NBCC`'s 1:2 bonus (`ratio = 1.5`, ex-date `2024-10-07`), odd pre-event NSE share counts (e.g. `4,636,451 * 1.5 = 6,954,676.5`) produce `.5` volumes on `2023-11-12`, `2024-01-20`, and `2024-03-02`. `volume` is exported as `float64` to preserve exact share-conservation arithmetic.

## Trading Series Eligibility (`EQ` vs `BE`/`BZ`)
- The Git & Data Guide specifies `EQ` series. `parse_bhavcopy_csv` prioritizes `EQ` and excludes debt (`N1`, `N2`, `N3`) and block-deal (`BL`) series.
- For temporary NSE Trade-to-Trade (`BE`/`BZ`) surveillance periods where no `EQ` row exists (`JPPOWER` on `2024-03-02`/`2024-03-15`, `TATAINVEST` on `2024-03-02`/`2024-03-15`/`2024-05-18`, `TTML` on `2022-11-25`/`2025-09-08`), legitimate equity bars are retained for continuity and explicitly flagged in `flags.csv` as `non_eq_series`.

## Data Quality Flags (`data/processed/flags.csv`)
`validate_prices(..., pre_clean_df=...)` logs both pre-clean structural violations and post-clean anomalies:
- `missing_ohlc`, `price_above_zero`, `volume_not_negative`, `ohlc_bounds`, `one_row_per_date_ticker` — Logged from `pre_clean_df` before `clean_prices` drops invalid/duplicate rows.
- `not_a_weekday` — Weekend special trading sessions (e.g., Muhurat trading `2023-11-12`, Saturday sessions `2024-01-20`, `2024-03-02`, `2024-05-18`, Budget Sunday `2026-02-01`, Muhurat `2026-11-08`), reconciled from NSE bhavcopies.
- `missing_trading_days` — Calendar gaps `> 4` days (`MAX_CALENDAR_GAP_DAYS = 4`), e.g. Easter/Good Friday holiday window ending `2022-04-18` (46 flags, left unfilled).
- `non_eq_series` — Equity observations recorded under `BE`/`BZ` trade-to-trade series.
- `move_beyond_20pct` — Daily moves `> 20%` (`2023-01-30 ATGL` `-20.00%`; `2024-04-23 ASTERDM` `-22.18%` due to ₹118 special dividend, retained unadjusted).
- `zero_volume` — Any remaining zero-volume rows (note: `2026-01-15` holiday phantom rows were removed and 61 active-session zero-volume bars were patched from NSE bhavcopies).

## Known Limitations & Survivorship Bias
- **Survivorship Bias:** Sampling from current NIFTY 500 constituents introduces survivorship bias; delisted or demoted companies from 2021–2026 are excluded.
- **Listing Dates:** `FIVESTAR`, `RRKABEL`, `HEXT`, and `ATHERENERG` start on their respective NSE listing dates rather than `2021-12-20`.
- **Historical Symbol Changes:** `ZOMATO -> ETERNAL` and `NBVENTURES -> NAVA` are mapped via ISIN in `parse_bhavcopy_csv` using `nifty500_constituents.csv`.

## Contract 1 Export Format (`data/processed/prices.csv`)
Columns (exact order): `date,ticker,open,high,low,close,volume` (`volume` exported as `float64`).

## Setup, Build, Update, Export & Test Commands
```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest

# 2. (Optional) Re-run stratified NIFTY 500 universe selection (seed=42)
.\.venv\Scripts\python.exe -m data.select_universe

# 3. Full historical build (downloads, reconciles NSE bhavcopy, persists actions, exports CSVs)
.\.venv\Scripts\python.exe -m data.build_all

# 4. Daily incremental update (idempotent; seeds SQLite from prices.csv if missing)
.\.venv\Scripts\python.exe -m data.update

# 5. Run data pipeline unit & regression tests
.\.venv\Scripts\python.exe -m pytest data/tests -v
```
