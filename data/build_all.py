"""One-time full historical build entry point for the Singularity data pipeline."""

import pandas as pd

from data.clean import clean_prices
from data.config import (
    BHAVCOPY_DIR,
    CORPORATE_ACTIONS_FILE,
    DB_PATH,
    FLAGS_CSV_PATH,
    PRICES_CSV_PATH,
    STOCKS_DIR,
    TICKERS_FILE,
    default_date_range,
    load_corporate_actions,
    load_tickers,
)
from data.download import downloaded_splits, download_stocks_yfinance
from data.reconcile import reconcile_with_bhavcopy
from data.store import export_prices_csv, replace_snapshot
from data.validate import validate_prices


def build_all() -> dict:
    """Download full 5-year history, reconcile with NSE bhavcopy, clean, validate, and export."""
    tickers = load_tickers(TICKERS_FILE)
    start_date, end_date = default_date_range()

    raw_df = download_stocks_yfinance(tickers, start=start_date, end=end_date, raw_dir=STOCKS_DIR, save_raw=True)
    ledger_actions = load_corporate_actions(CORPORATE_ACTIONS_FILE)
    if not ledger_actions.empty:
        ledger_actions = ledger_actions[ledger_actions["ticker"].isin(set(tickers))]
    yf_actions = downloaded_splits(raw_df)
    splits_df = (
        pd.concat([ledger_actions, yf_actions], ignore_index=True)
        .drop_duplicates(subset=["date", "ticker"], keep="first")
        .sort_values(["date", "ticker"])
        .reset_index(drop=True)
    )
    cleaned = clean_prices(raw_df)
    reconciled, rec_stats = reconcile_with_bhavcopy(
        cleaned,
        tickers=tickers,
        bhavcopy_dir=BHAVCOPY_DIR,
        splits_df=splits_df,
    )
    missing = set(tickers) - set(reconciled["ticker"])
    if missing:
        raise ValueError(f"Incomplete build, no bars for {sorted(missing)}")
    replace_snapshot(reconciled, splits_df, DB_PATH)

    full_df = export_prices_csv(db_path=DB_PATH, csv_path=PRICES_CSV_PATH)
    report = validate_prices(full_df, flags_path=FLAGS_CSV_PATH, pre_clean_df=raw_df)
    report["reconciliation"] = rec_stats
    return report


if __name__ == "__main__":
    report = build_all()
    print("Build complete:", report)
