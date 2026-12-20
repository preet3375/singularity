"""Daily incremental update entry point for the Singularity data pipeline."""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable
import pandas as pd

from data.adjust import apply_split_adjustments
from data.clean import clean_prices
from data.config import (
    DB_PATH,
    FLAGS_CSV_PATH,
    PRICES_CSV_PATH,
    TICKERS_FILE,
    default_date_range,
    load_tickers,
)
from data.download import download_stocks_yfinance
from data.store import (
    apply_corporate_action_to_db,
    export_prices_csv,
    get_applied_corporate_actions,
    get_last_date,
    init_db,
    upsert_prices,
)
from data.validate import validate_prices

Fetcher = Callable[[list[str], date, date], pd.DataFrame]


def _seed_db_from_csv_if_needed(db_path: Path, prices_csv_path: Path) -> None:
    """Seed SQLite from existing prices.csv when running in a fresh environment (e.g. CI)."""
    if get_last_date(db_path) is None and prices_csv_path.exists():
        existing = pd.read_csv(prices_csv_path)
        cleaned = clean_prices(existing)
        if not cleaned.empty:
            upsert_prices(cleaned, db_path=db_path)


def update(
    today: date | None = None,
    tickers: list[str] | None = None,
    db_path: Path = DB_PATH,
    prices_csv_path: Path = PRICES_CSV_PATH,
    flags_path: Path = FLAGS_CSV_PATH,
    fetcher: Fetcher | None = None,
    splits_df: pd.DataFrame | None = None,
) -> dict:
    """Idempotently fetch missing trading days, clean, apply splits, validate, store, and export CSVs."""
    ref_today = today or date.today()
    symbols = tickers if tickers is not None else load_tickers(TICKERS_FILE)
    init_db(db_path)
    _seed_db_from_csv_if_needed(db_path, prices_csv_path)

    last_date_str = get_last_date(db_path)
    if last_date_str is None:
        start_date, end_date = default_date_range(ref_today)
    else:
        last_dt = datetime.strptime(last_date_str, "%Y-%m-%d").date()
        # Small 5-day overlap handles market holidays and late-settling data safely.
        start_date = last_dt - timedelta(days=5)
        end_date = ref_today + timedelta(days=1)

    fetch_fn = fetcher or (lambda t, s, e: download_stocks_yfinance(t, s, e, save_raw=False))
    raw_df = fetch_fn(symbols, start_date, end_date) if start_date < end_date else pd.DataFrame()

    if raw_df is not None and not raw_df.empty:
        cleaned = clean_prices(raw_df)
        already_applied = get_applied_corporate_actions(db_path)
        if not already_applied.empty:
            cleaned = apply_split_adjustments(cleaned, splits_df=already_applied)
        upsert_prices(cleaned, db_path=db_path)

    if splits_df is not None and not splits_df.empty:
        for _, row in splits_df.iterrows():
            apply_corporate_action_to_db(
                ticker=str(row["ticker"]),
                ex_date=str(row["date"]),
                ratio=float(row["ratio"]),
                db_path=db_path,
            )

    full_df = export_prices_csv(db_path=db_path, csv_path=prices_csv_path)
    return validate_prices(full_df, flags_path=flags_path, pre_clean_df=raw_df)


def main() -> None:
    report = update()
    print("Update complete:", report)


if __name__ == "__main__":
    main()
