"""One-time full historical build entry point for the Singularity data pipeline."""

from data.adjust import apply_split_adjustments
from data.clean import clean_prices
from data.config import (
    DB_PATH,
    FLAGS_CSV_PATH,
    PRICES_CSV_PATH,
    STOCKS_DIR,
    TICKERS_FILE,
    default_date_range,
    load_tickers,
)
from data.download import download_stocks_yfinance
from data.store import export_prices_csv, init_db, upsert_prices
from data.validate import validate_prices


def build_all() -> dict:
    """Download full 5-year history, clean, validate, store in SQLite, and export CSVs."""
    tickers = load_tickers(TICKERS_FILE)
    start_date, end_date = default_date_range()

    init_db(DB_PATH)
    raw_df = download_stocks_yfinance(tickers, start=start_date, end=end_date, raw_dir=STOCKS_DIR, save_raw=True)
    cleaned = clean_prices(raw_df)
    adjusted = apply_split_adjustments(cleaned)
    upsert_prices(adjusted, db_path=DB_PATH)

    full_df = export_prices_csv(db_path=DB_PATH, csv_path=PRICES_CSV_PATH)
    return validate_prices(full_df, flags_path=FLAGS_CSV_PATH)


if __name__ == "__main__":
    report = build_all()
    print("Build complete:", report)
