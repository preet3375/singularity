"""Validate cleaned and pre-cleaned data, flag anomalies, and write flags.csv."""

from math import isfinite
from pathlib import Path
import pandas as pd

from data.config import ANOMALY_RETURN_THRESHOLD, BHAVCOPY_DIR, FLAGS_CSV_PATH, MAX_CALENDAR_GAP_DAYS


def flag_anomalies(
    df: pd.DataFrame,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
) -> pd.DataFrame:
    """Return rows whose absolute daily close-to-close return exceeds return_threshold."""
    if df.empty:
        return pd.DataFrame(columns=list(df.columns) + ["ret"])

    ordered = df.sort_values(["ticker", "date"]).copy()
    ordered["ret"] = ordered.groupby("ticker")["close"].pct_change()
    flagged = ordered[ordered["ret"].abs() > return_threshold].copy()
    return flagged.reset_index(drop=True)


def find_missing_trading_days(
    df: pd.DataFrame,
    max_gap_days: int = MAX_CALENDAR_GAP_DAYS,
) -> pd.DataFrame:
    """Identify ticker date gaps exceeding max_gap_days calendar days."""
    if df.empty:
        return pd.DataFrame(columns=["ticker", "prev_date", "next_date", "gap_days"])

    ordered = df.sort_values(["ticker", "date"]).copy()
    ordered["_dt"] = pd.to_datetime(ordered["date"], errors="coerce")
    ordered = ordered.dropna(subset=["_dt"])
    ordered["_prev_dt"] = ordered.groupby("ticker")["_dt"].shift(1)
    ordered["gap_days"] = (ordered["_dt"] - ordered["_prev_dt"]).dt.days

    gaps = ordered[ordered["gap_days"] > max_gap_days][["ticker", "_prev_dt", "_dt", "gap_days"]].copy()
    gaps = gaps.rename(columns={"_prev_dt": "prev_date", "_dt": "next_date"})
    gaps["prev_date"] = gaps["prev_date"].dt.strftime("%Y-%m-%d")
    gaps["next_date"] = gaps["next_date"].dt.strftime("%Y-%m-%d")
    return gaps.reset_index(drop=True)


def find_incomplete_session_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Identify (date, ticker) pairs missing on dates where other tickers traded."""
    cols = ["date", "ticker"]
    if df.empty or df["ticker"].nunique() <= 1:
        return pd.DataFrame(columns=cols)

    tickers = sorted(df["ticker"].dropna().astype(str).unique())
    first_seen = df.groupby("ticker")["date"].min().to_dict()
    present = set(zip(df["date"].astype(str), df["ticker"].astype(str)))

    missing_rows: list[dict[str, str]] = []
    for dt, grp in df.groupby("date"):
        dt_str = str(dt)
        if len(grp) == len(tickers):
            continue
        for ticker in tickers:
            if dt_str >= str(first_seen[ticker]) and (dt_str, ticker) not in present:
                missing_rows.append({"date": dt_str, "ticker": ticker})

    return pd.DataFrame(missing_rows, columns=cols)


def find_ohlc_violations(df: pd.DataFrame, include_zero_volume: bool = True) -> pd.DataFrame:
    """Identify rows with missing OHLC, non-positive prices, negative/zero volume, or invalid OHLC bounds."""
    cols = ["date", "ticker", "check", "detail"]
    if df.empty:
        return pd.DataFrame(columns=cols)

    records: list[dict[str, str]] = []
    dates = pd.to_datetime(df["date"], format="mixed", errors="coerce")
    dates = dates.dt.strftime("%Y-%m-%d").fillna(df["date"].astype(str))
    tickers = df["ticker"].astype(str).str.strip().str.upper()
    values = df.reindex(columns=["open", "high", "low", "close", "volume"])
    values = values.apply(pd.to_numeric, errors="coerce")
    for d, t, (o, h, l, c, v) in zip(dates, tickers, values.itertuples(index=False, name=None)):
        missing_cols = [
            name for name, val in (("open", o), ("high", h), ("low", l), ("close", c))
            if pd.isna(val) or not isfinite(val)
        ]
        if missing_cols:
            records.append(
                {
                    "date": d,
                    "ticker": t,
                    "check": "missing_ohlc",
                    "detail": f"missing price columns: {', '.join(missing_cols)}",
                }
            )
        if any(pd.notna(x) and x <= 0 for x in (o, h, l, c)):
            records.append(
                {
                    "date": d,
                    "ticker": t,
                    "check": "price_above_zero",
                    "detail": f"non-positive OHLC ({o}, {h}, {l}, {c})",
                }
            )
        if pd.isna(v) or not isfinite(v):
            records.append({"date": d, "ticker": t, "check": "missing_volume",
                            "detail": "missing or non-finite volume"})
        elif v < 0:
            records.append(
                {
                    "date": d,
                    "ticker": t,
                    "check": "volume_not_negative",
                    "detail": f"negative volume ({v})",
                }
            )
        elif include_zero_volume and pd.notna(v) and v == 0:
            records.append(
                {
                    "date": d,
                    "ticker": t,
                    "check": "zero_volume",
                    "detail": "zero traded volume; verify holiday or NSE bhavcopy",
                }
            )
        if all(pd.notna(x) for x in (o, h, l, c)) and (l > o or l > c or h < o or h < c or l > h):
            records.append(
                {
                    "date": d,
                    "ticker": t,
                    "check": "ohlc_bounds",
                    "detail": f"invalid bounds O={o} H={h} L={l} C={c}",
                }
            )
    return pd.DataFrame(records, columns=cols)


def find_weekend_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Identify rows whose date falls on a Saturday or Sunday."""
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker"])
    dts = pd.to_datetime(df["date"], errors="coerce")
    mask = dts.dt.day_of_week >= 5
    return df.loc[mask, ["date", "ticker"]].reset_index(drop=True)


def find_non_eq_series_rows(
    df: pd.DataFrame,
    bhavcopy_dir: Path = BHAVCOPY_DIR,
) -> pd.DataFrame:
    """Identify exported rows whose NSE bhavcopy series is non-EQ (e.g. BE/BZ trade-to-trade)."""
    cols = ["date", "ticker", "check", "detail"]
    if df.empty or not bhavcopy_dir.exists():
        return pd.DataFrame(columns=cols)

    present = set(zip(df["date"].astype(str), df["ticker"].astype(str)))
    records: list[dict[str, str]] = []
    for path in sorted(bhavcopy_dir.glob("*.csv")):
        d_str = path.stem
        bhav = pd.read_csv(path)
        srs_col = "SctySrs" if "SctySrs" in bhav.columns else ("SERIES" if "SERIES" in bhav.columns else None)
        sym_col = "TckrSymb" if "TckrSymb" in bhav.columns else ("SYMBOL" if "SYMBOL" in bhav.columns else None)
        if srs_col is None or sym_col is None:
            continue
        bhav[srs_col] = bhav[srs_col].astype(str).str.strip().str.upper()
        bhav[sym_col] = bhav[sym_col].astype(str).str.strip().str.upper()
        eq_syms = set(bhav.loc[bhav[srs_col] == "EQ", sym_col])
        non_eq = bhav[bhav[srs_col].isin(("BE", "BZ"))]
        for _, r in non_eq.iterrows():
            t = r[sym_col]
            if t in eq_syms or (d_str, t) not in present:
                continue
            records.append(
                {
                    "date": d_str,
                    "ticker": t,
                    "check": "non_eq_series",
                    "detail": f"series={r[srs_col]}; equity trade-to-trade segment, kept for continuity",
                }
            )
    if not records:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(records, columns=cols).drop_duplicates(subset=["date", "ticker", "check"])


def build_flags_log(
    df: pd.DataFrame,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
    max_gap_days: int = MAX_CALENDAR_GAP_DAYS,
    include_structural_only: bool = False,
) -> pd.DataFrame:
    """Collect sanity-check flags in (date, ticker, check, detail) format."""
    cols = ["date", "ticker", "check", "detail"]
    if df.empty:
        return pd.DataFrame(columns=cols)

    entries: list[pd.DataFrame] = []

    ohlc = find_ohlc_violations(df, include_zero_volume=not include_structural_only)
    if not ohlc.empty:
        entries.append(ohlc)

    dups = df[df.duplicated(subset=["date", "ticker"], keep=False)]
    if not dups.empty:
        dup_log = dups[["date", "ticker"]].drop_duplicates().copy()
        dup_log["date"] = pd.to_datetime(dup_log["date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d").fillna(dup_log["date"].astype(str))
        dup_log["ticker"] = dup_log["ticker"].astype(str).str.strip().str.upper()
        dup_log["check"] = "one_row_per_date_ticker"
        dup_log["detail"] = "duplicate (date, ticker) row detected"
        entries.append(dup_log[cols])

    if not include_structural_only:
        weekends = find_weekend_rows(df)
        if not weekends.empty:
            wk_log = weekends.copy()
            wk_log["check"] = "not_a_weekday"
            wk_log["detail"] = "weekend trading date (check special session e.g. Muhurat)"
            entries.append(wk_log[cols])

        incomplete = find_incomplete_session_rows(df)
        if not incomplete.empty:
            inc_log = incomplete.copy()
            inc_log["check"] = "missing_session_ticker"
            inc_log["detail"] = "ticker missing on active market date"
            entries.append(inc_log[cols])

        gaps = find_missing_trading_days(df, max_gap_days=max_gap_days)
        if not gaps.empty:
            gap_log = pd.DataFrame(
                {
                    "date": gaps["next_date"],
                    "ticker": gaps["ticker"],
                    "check": "missing_trading_days",
                    "detail": gaps.apply(
                        lambda r: f"gap of {int(r['gap_days'])} calendar days since {r['prev_date']}",
                        axis=1,
                    ),
                }
            )
            entries.append(gap_log[cols])

        moves = flag_anomalies(df, return_threshold=return_threshold)
        if not moves.empty:
            move_log = pd.DataFrame(
                {
                    "date": moves["date"],
                    "ticker": moves["ticker"],
                    "check": "move_beyond_20pct",
                    "detail": moves["ret"].apply(lambda r: f"daily return {r:+.2%}; verify corporate action"),
                }
            )
            entries.append(move_log[cols])

        non_eq = find_non_eq_series_rows(df)
        if not non_eq.empty:
            entries.append(non_eq[cols])

    if not entries:
        return pd.DataFrame(columns=cols)
    return (
        pd.concat(entries, ignore_index=True)
        .drop_duplicates(subset=["date", "ticker", "check"])
        .sort_values(["date", "ticker", "check"])
        .reset_index(drop=True)
    )


def validate_prices(
    df: pd.DataFrame,
    flags_path: Path | None = FLAGS_CSV_PATH,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
    pre_clean_df: pd.DataFrame | None = None,
) -> dict:
    """Run validation checks (including pre-clean structural checks), write flags.csv, and return summary."""
    flags = flag_anomalies(df, return_threshold=return_threshold)
    gaps = find_missing_trading_days(df)

    log_parts: list[pd.DataFrame] = []
    if pre_clean_df is not None and not pre_clean_df.empty:
        pre_flags = build_flags_log(pre_clean_df, return_threshold=return_threshold, include_structural_only=True)
        if not pre_flags.empty:
            log_parts.append(pre_flags)

    post_flags = build_flags_log(df, return_threshold=return_threshold, include_structural_only=False)
    if not post_flags.empty:
        log_parts.append(post_flags)

    if log_parts:
        all_flags = (
            pd.concat(log_parts, ignore_index=True)
            .drop_duplicates(subset=["date", "ticker", "check"])
            .sort_values(["date", "ticker", "check"])
            .reset_index(drop=True)
        )
    else:
        all_flags = pd.DataFrame(columns=["date", "ticker", "check", "detail"])

    if flags_path is not None:
        flags_path.parent.mkdir(parents=True, exist_ok=True)
        all_flags.to_csv(flags_path, index=False)

    return {
        "stocks": int(df["ticker"].nunique()) if not df.empty else 0,
        "rows": int(len(df)),
        "date_min": str(df["date"].min()) if not df.empty else None,
        "date_max": str(df["date"].max()) if not df.empty else None,
        "null_values": int(df.isna().sum().sum()),
        "flagged_moves": int(len(flags)),
        "large_gaps": int(len(gaps)),
        "total_flags": int(len(all_flags)),
    }
