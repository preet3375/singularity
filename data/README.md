# Singularity Data Pipeline (`data/`)

Historical and daily NSE OHLCV data collection, cleaning, corporate-action adjustment, validation, and export.

## Structure
- `raw/` — Untouched raw downloads (`bhavcopy/`, `stocks/`, `corporate_actions/`). Never edit by hand.
- `processed/` — Generated outputs (`singularity.db`, `prices.csv`, `flags.csv`).
- `tickers.txt` — List of 50+ NSE symbols.
- `config.py` — Paths, date range, and request pacing.
- `download.py`, `parse.py`, `clean.py`, `adjust.py`, `validate.py`, `store.py` — Pipeline stages.
- `build_all.py` — One-time full historical build.
- `update.py` — Daily incremental update entry point.
- `tests/` — Unit tests and `sample_data/` fixtures.

## How to Run
```bash
# Full historical build (one-time)
python -m data.build_all

# Daily incremental update
python -m data.update

# Run tests
pytest data/tests
```

## Data Format
Standardized `prices.csv` Contract 1 columns:
`date, ticker, open, high, low, close, volume` (ISO `YYYY-MM-DD` dates, decimal prices, integer `volume`).

`singularity.db` also retains `adj_close` alongside `close` for internal corporate-action verification.

## Universe & Sources
- **Universe (`tickers.txt`):** 65 NSE symbols across large-, mid-, and small-cap stocks over a 5-year lookback window (`LOOKBACK_DAYS = 365 * 5 + 2`).
- **Primary source:** `yfinance` (`auto_adjust=False`) downloaded on `2026-12-16` into `data/raw/stocks/`.
- **Secondary / Official NSE directories:** `data/raw/bhavcopy/` and `data/raw/corporate_actions/` for NSE bhavcopy and corporate-action cross-checks.
- **Reason:** `yfinance` provides fast, reproducible 5-year OHLCV history across all 65 tickers while `auto_adjust=False` preserves raw OHLC prices alongside `adj_close`.

## Known Issues & Sanity Checks
- `validate.py` runs OHLC bounds, non-positive price, negative volume, duplicate `(date, ticker)`, weekend date, missing trading day (`> 7` calendar days), and `±20%` daily move checks, logging every flag to `processed/flags.csv` (`date, ticker, check, detail`).
- `2026-04-30, VEDL` shows a `-64.90%` daily move in `flags.csv` (verify corporate action / demerger before strategy use).
