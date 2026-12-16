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
Standardized `prices.csv` columns:
`Date, Ticker, Open, High, Low, Close, Volume`

## Data Sources
- Primary: NSE historical data / daily bhavcopy & corporate actions
- Secondary verification: `yfinance`

## Known Issues
- To be documented as pipeline stages are implemented.
