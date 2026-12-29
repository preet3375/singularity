"""Reconcile missing NSE trading sessions and zero-volume records against NSE bhavcopy."""

from datetime import date, datetime
from pathlib import Path
from typing import Callable
import pandas as pd

from data.adjust import apply_split_adjustments
from data.clean import clean_prices
from data.config import (
    BHAVCOPY_DIR,
    CONFIRMED_HOLIDAYS,
    CONFIRMED_SPECIAL_SESSIONS,
    STANDARD_COLUMNS,
    VENDOR_RIGHTS_REPAIR_WINDOWS,
)
from data.download import create_nse_session, download_nse_bhavcopy

BhavcopyFetcher = Callable[[date, list[str] | None], pd.DataFrame]


def _default_bhavcopy_fetcher(bhavcopy_dir: Path) -> BhavcopyFetcher:
    session = None

    def _fetch(d: date, tickers: list[str] | None) -> pd.DataFrame:
        nonlocal session
        if session is None and not (bhavcopy_dir / f"{d}.csv").exists():
            session = create_nse_session()
        return download_nse_bhavcopy(d, tickers=tickers, bhavcopy_dir=bhavcopy_dir, session=session)

    return _fetch


def reconcile_with_bhavcopy(
    df: pd.DataFrame,
    tickers: list[str],
    bhavcopy_dir: Path = BHAVCOPY_DIR,
    special_sessions: tuple[str, ...] = CONFIRMED_SPECIAL_SESSIONS,
    confirmed_holidays: tuple[str, ...] = CONFIRMED_HOLIDAYS,
    bhavcopy_fetcher: BhavcopyFetcher | None = None,
    splits_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Reconcile missing special sessions and zero-volume rows using NSE bhavcopy."""
    if df.empty:
        return df.copy(), {"removed_holiday_rows": 0, "fixed_zero_volume": 0, "added_missing_rows": 0}

    out = df.copy()
    fetcher = bhavcopy_fetcher or _default_bhavcopy_fetcher(bhavcopy_dir)
    min_date = str(out["date"].min())
    max_date = str(out["date"].max())

    # 1. Remove confirmed holiday phantom rows and verify any zero-volume dates
    zero_dates = sorted(out.loc[out["volume"] == 0, "date"].unique())
    holiday_mask = out["date"].isin(confirmed_holidays)
    removed_holiday_rows = int(holiday_mask.sum())
    out = out.loc[~holiday_mask].copy()
    fixed_zero_volume = 0

    for d_str in sorted(set(zero_dates) - set(confirmed_holidays)):
        d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
        bhav = clean_prices(fetcher(d_obj, tickers))
        bhav = bhav.loc[bhav["date"] == d_str]
        bhav = apply_split_adjustments(bhav, splits_df=splits_df)
        if bhav.empty:
            # An unavailable report does not establish a market holiday.
            continue

        bhav_by_ticker = bhav.set_index("ticker")
        zero_mask = (out["date"] == d_str) & (out["volume"] == 0)
        for idx, row in out[zero_mask].iterrows():
            t = row["ticker"]
            if t in bhav_by_ticker.index:
                nse_row = bhav_by_ticker.loc[t]
                if float(nse_row["volume"]) > 0:
                    for col in ("open", "high", "low", "close", "adj_close", "volume"):
                        out.at[idx, col] = float(nse_row[col])
                    fixed_zero_volume += 1

    # 2. Fill confirmed special trading sessions & any incomplete session dates
    first_seen = out.groupby("ticker")["date"].min().to_dict()
    present = set(zip(out["date"], out["ticker"]))
    session_counts = out.groupby("date")["ticker"].nunique()
    incomplete_dates = session_counts[session_counts < len(tickers)].index.tolist()

    target_dates = sorted(
        {d for d in special_sessions if min_date <= d <= max_date} | set(incomplete_dates)
    )

    added_frames: list[pd.DataFrame] = []
    added_missing_rows = 0

    for d_str in target_dates:
        missing_tickers = [
            t for t in tickers if d_str >= str(first_seen.get(t, "9999-12-31")) and (d_str, t) not in present
        ]
        if not missing_tickers:
            continue

        d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
        bhav = clean_prices(fetcher(d_obj, missing_tickers))
        bhav = apply_split_adjustments(bhav, splits_df=splits_df)
        if bhav.empty:
            continue

        bhav = bhav[(bhav["date"] == d_str) & bhav["ticker"].isin(missing_tickers)].copy()
        if not bhav.empty:
            added_missing_rows += len(bhav)
            added_frames.append(bhav[STANDARD_COLUMNS])
            for t in bhav["ticker"]:
                present.add((d_str, t))

    if added_frames:
        out = pd.concat([out, *added_frames], ignore_index=True)

    repaired_vendor_rows = 0
    for repair_ticker, start_str, end_str in VENDOR_RIGHTS_REPAIR_WINDOWS:
        window_mask = (
            (out["ticker"] == repair_ticker)
            & (out["date"] >= start_str)
            & (out["date"] <= end_str)
        )
        for d_str in sorted(out.loc[window_mask, "date"].unique()):
            d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
            bhav = clean_prices(fetcher(d_obj, [repair_ticker]))
            bhav = apply_split_adjustments(bhav, splits_df=splits_df)
            bhav = bhav[(bhav["date"] == d_str) & (bhav["ticker"] == repair_ticker)]
            if bhav.empty:
                continue
            nse_row = bhav.iloc[0]
            row_mask = (out["ticker"] == repair_ticker) & (out["date"] == d_str)
            for col in ("open", "high", "low", "close", "adj_close", "volume"):
                out.loc[row_mask, col] = float(nse_row[col])
            repaired_vendor_rows += int(row_mask.sum())

    out = clean_prices(out)
    stats = {
        "removed_holiday_rows": removed_holiday_rows,
        "fixed_zero_volume": fixed_zero_volume,
        "added_missing_rows": added_missing_rows,
        "repaired_vendor_rows": repaired_vendor_rows,
    }
    return out, stats
