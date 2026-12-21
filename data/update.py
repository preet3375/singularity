"""Daily incremental update entry point for the Singularity data pipeline."""

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable
import pandas as pd

from data.adjust import apply_split_adjustments
from data.clean import clean_prices
from data.config import (
    CONTRACT_1_COLUMNS,
    DB_PATH,
    FLAGS_CSV_PATH,
    PRICES_CSV_PATH,
    TICKERS_FILE,
    default_date_range,
    load_tickers,
)
from data.download import downloaded_splits, download_stocks_yfinance
from data.reconcile import reconcile_with_bhavcopy
from data.store import (
    apply_corporate_action_to_db,
    export_prices_csv,
    get_applied_corporate_actions,
    get_last_date,
    init_db,
    replace_snapshot,
    upsert_prices,
)
from data.validate import validate_prices

Fetcher = Callable[[list[str], date, date], pd.DataFrame]


def _seed_db_from_csv_if_needed(db_path: Path, prices_csv_path: Path) -> None:
    """Seed SQLite from existing prices.csv when running in a fresh environment (e.g. CI)."""
    if get_last_date(db_path) is None and prices_csv_path.exists():
        # Use Python's round-trip float parser to avoid changing untouched bars.
        numeric = {col: float for col in CONTRACT_1_COLUMNS if col not in ("date", "ticker")}
        existing = pd.read_csv(prices_csv_path, converters=numeric)
        cleaned = clean_prices(existing)
        if len(cleaned) != len(existing):
            raise ValueError("Invalid price snapshot. Repair it before updating.")
        ledger = prices_csv_path.with_suffix(".actions.csv")
        actions = pd.read_csv(ledger) if ledger.exists() else pd.DataFrame(columns=["date", "ticker", "ratio"])
        replace_snapshot(cleaned, actions, db_path)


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

    if raw_df is None:
        raw_df = pd.DataFrame()
    events = downloaded_splits(raw_df) if splits_df is None else splits_df
    # Adjust stored history first. Yahoo's overlapping bars already reflect
    # splits, so writing those bars before the adjustment would scale them twice.
    for event in events.itertuples(index=False):
        if pd.Timestamp(event.date).date() <= ref_today:
            apply_corporate_action_to_db(
                ticker=str(event.ticker), ex_date=str(event.date),
                ratio=float(event.ratio), db_path=db_path,
            )

    if not raw_df.empty:
        cleaned = clean_prices(raw_df)
        applied = get_applied_corporate_actions(db_path)
        if fetcher is None:
            cleaned, _ = reconcile_with_bhavcopy(cleaned, tickers=symbols, splits_df=applied)
        elif "Stock Splits" not in raw_df:
            # Custom raw feeds provide unadjusted bars and explicit events.
            cleaned = apply_split_adjustments(cleaned, splits_df=applied)
        upsert_prices(cleaned, db_path=db_path)

    full_df = export_prices_csv(db_path=db_path, csv_path=prices_csv_path)
    return validate_prices(full_df, flags_path=flags_path, pre_clean_df=raw_df)


def main() -> None:
    report = update()
    print("Update complete:", report)


if __name__ == "__main__":
    main()
