# Singularity Data Pipeline (`data/`)

Historical and daily NSE OHLCV data collection, cleaning, corporate-action adjustment, NSE bhavcopy reconciliation, validation, and export.

## Structure
- `raw/` — Untouched raw downloads (`nifty500_constituents.csv`, `stocks/`, `bhavcopy/`, `corporate_actions/`). Never edit by hand.
- `processed/` — Generated outputs (`singularity.db`, `prices.csv`, `prices.actions.csv`, `flags.csv`, `universe_sectors.csv`).
- `tickers.txt` — 50 stocks sampled from one saved NIFTY 500 constituent list. Historical results can still have survivorship bias.
- `select_universe.py` — Automated stratified random sampler for NIFTY 500.
- `config.py` — Paths, date range, Contract 1 schema, and confirmed NSE special-session / holiday dates.
- `download.py`, `parse.py`, `clean.py`, `adjust.py`, `reconcile.py`, `validate.py`, `store.py` — Pipeline stages.
- `build_all.py` — One-time full historical build (with NSE bhavcopy reconciliation & split adjustments).
- `update.py` — Daily incremental update entry point (with persistent corporate-action tracking).
- `tests/` — Unit and regression tests.

## Universe Selection Methodology (Stratified Random Sampling)
To avoid selection bias (such as picking popular or historically high-performing stocks), the 50-stock universe is generated automatically by `data/select_universe.py`:

1. **Source:** Fetch the official NIFTY 500 constituent list with sector (`Industry`) classifications from `https://niftyindices.com/IndexConstituent/ind_nifty500list.csv` (saved untouched to `data/raw/nifty500_constituents.csv`).
2. **Group & Percentage:** Group all 500 companies by `Industry` and compute each sector's percentage share of the NIFTY 500.
3. **Proportional Allocation:** Allocate `N = 50` slots across sectors using exact proportional quotas and the largest-remainder method (ties broken deterministically by sector name).
4. **Reproducible Sampling:** Sort each sector deterministically by `(Industry, Symbol)` and sample without replacement using `numpy.random.default_rng(seed=42)`.
5. **No Manual Overrides:** No stocks were manually added, removed, or swapped after sampling.

- **Random Seed:** `42`
- **Target Universe Size:** `50`

### Sector Breakdown (`seed=42`)
| Sector | NIFTY 500 Count | NIFTY 500 % | Selected |
| :--- | ---: | ---: | ---: |
| Automobile and Auto Components | 40 | 8.0% | 4 |
| Capital Goods | 69 | 13.8% | 7 |
| Chemicals | 26 | 5.2% | 3 |
| Construction | 13 | 2.6% | 1 |
| Construction Materials | 11 | 2.2% | 1 |
| Consumer Durables | 16 | 3.2% | 2 |
| Consumer Services | 23 | 4.6% | 2 |
| Diversified | 1 | 0.2% | 0 |
| Fast Moving Consumer Goods | 28 | 5.6% | 3 |
| Financial Services | 98 | 19.6% | 10 |
| Healthcare | 44 | 8.8% | 4 |
| Information Technology | 25 | 5.0% | 3 |
| Media Entertainment & Publication | 4 | 0.8% | 0 |
| Metals & Mining | 20 | 4.0% | 2 |
| Oil Gas & Consumable Fuels | 19 | 3.8% | 2 |
| Power | 19 | 3.8% | 2 |
| Realty | 14 | 2.8% | 1 |
| Services | 14 | 2.8% | 1 |
| Telecommunication | 11 | 2.2% | 1 |
| Textiles | 5 | 1.0% | 1 |
| **Total** | **500** | **100.0%** | **50** |

### Final Selected 50 Tickers (`data/tickers.txt`)
`ANANDRATHI`, `ASTERDM`, `ASTRAL`, `ATGL`, `ATHERENERG`, `AVANTIFEED`, `BANDHANBNK`, `CARBORUNIV`, `CENTRALBK`, `CHAMBLFERT`, `ETERNAL`, `FACT`, `FIVESTAR`, `GAIL`, `GODREJCP`, `GODREJPROP`, `HEROMOTOCO`, `HEXT`, `ICICIBANK`, `INDIACEM`, `INDIGO`, `INFY`, `INOXWIND`, `IRCTC`, `J&KBANK`, `JPPOWER`, `JSL`, `JUBLINGREA`, `KAJARIACER`, `M&MFIN`, `MAZDOCK`, `MFSL`, `MRF`, `NATCOPHARM`, `NAVA`, `NBCC`, `NH`, `RKFORGE`, `RRKABEL`, `SARDAEN`, `SBILIFE`, `SHYAMMETL`, `TATACONSUM`, `TATAINVEST`, `TECHM`, `THANGAMAYL`, `TORNTPHARM`, `TRIDENT`, `TTML`, `USHAMART`

## Contract 1 Export Format (`data/processed/prices.csv`)
`prices.csv` strictly exports the 7 Contract 1 columns:
`date, ticker, open, high, low, close, volume` (with `volume` stored as `float64`).

## Validation & Reconciliation (`reconcile.py` & `validate.py`)
- **Pre-clean structural logging:** `validate_prices(..., pre_clean_df=raw_df)` logs missing OHLC (`missing_ohlc`), non-positive prices (`price_above_zero`), negative volume (`volume_not_negative`), OHLC bound errors (`ohlc_bounds`), and duplicate `(date, ticker)` rows (`one_row_per_date_ticker`) in `flags.csv` before `clean_prices` drops them.
- **NSE bhavcopy reconciliation:** `reconcile_with_bhavcopy()` verifies zero-volume rows (removing confirmed market holidays like `2026-01-15` and patching positive-volume sessions) and backfills special NSE trading sessions (`2023-11-12`, `2024-01-20`, `2024-03-02`, `2024-05-18`, `2026-02-01`, `2026-11-08`) with split adjustments applied.
- **Gap detection:** Flags any ticker gap `> 4` calendar days (`MAX_CALENDAR_GAP_DAYS = 4`) as well as incomplete session rows (`missing_session_ticker`).
- **Historical ticker changes.** Reconciliation matches an unambiguous ISIN in the saved constituent list before filtering symbols. This recovers four missing sessions and replaces two zero-volume bars for ETERNAL using ZOMATO equity trades (ISIN `INE758T01015`). A missing or wrong-date report alone never establishes a holiday.
- **Price bounds.** Invalid open or close bounds, missing or non-finite OHLCV, and negative volumes are excluded before writing prices. The incoming batch is also checked for the flags log.

## Split history and daily updates

Keep `prices.csv` and `prices.actions.csv` together. A fresh runner restores both to SQLite. The original snapshot through 2026-12-18 has no archived event ledger, so its committed ledger starts empty. A full build replaces the snapshot and records the split events returned for its download window.

The Yahoo download requests prices and split events together. The pipeline treats Yahoo OHLCV as already split-adjusted, applies newly observed events once to older stored bars, then replaces overlapping bars with the downloaded values. NSE reports and custom feeds without a `Stock Splits` column are treated as unadjusted. A custom feed can supply events through `splits_df`. An event missed outside the five-day overlap requires a full rebuild. Dividend and demerger returns are outside this split adjustment.

The scheduled workflow runs from `main`. It publishes the three processed price, action and flag files to `member1` only when that branch has no outstanding commits. Review those changes in a PR to `main`. The workflow skips publication while an earlier update or other work remains unmerged.

## How to Run
```bash
# 1. Reproduce the 50-stock universe (seed=42)
python -m data.select_universe

# 2. Full historical build (one-time)
python -m data.build_all

# 3. Daily incremental update
python -m data.update

# 4. Run tests
python -m pytest data/tests -v
```
