"""Validate cleaned data, flag anomalies, and cross-check against secondary sources."""

from pathlib import Path
import pandas as pd

from data.config import ANOMALY_RETURN_THRESHOLD, FLAGS_CSV_PATH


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


def find_missing_trading_days(df: pd.DataFrame, max_gap_days: int = 7) -> pd.DataFrame:
    """Identify ticker date gaps exceeding max_gap_days calendar days."""
    if df.empty:
        return pd.DataFrame(columns=["ticker", "prev_date", "next_date", "gap_days"])

    ordered = df.sort_values(["ticker", "date"]).copy()
    ordered["_dt"] = pd.to_datetime(ordered["date"])
    ordered["_prev_dt"] = ordered.groupby("ticker")["_dt"].shift(1)
    ordered["gap_days"] = (ordered["_dt"] - ordered["_prev_dt"]).dt.days

    gaps = ordered[ordered["gap_days"] > max_gap_days][["ticker", "_prev_dt", "_dt", "gap_days"]].copy()
    gaps = gaps.rename(columns={"_prev_dt": "prev_date", "_dt": "next_date"})
    gaps["prev_date"] = gaps["prev_date"].dt.strftime("%Y-%m-%d")
    gaps["next_date"] = gaps["next_date"].dt.strftime("%Y-%m-%d")
    return gaps.reset_index(drop=True)


def find_ohlc_violations(df: pd.DataFrame) -> pd.DataFrame:
    """Identify rows with non-positive prices, negative volume, or invalid OHLC bounds."""
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker", "check", "detail"])

    records: list[dict[str, str]] = []
    for _, row in df.iterrows():
        d = str(row["date"])
        t = str(row["ticker"])
        o, h, l, c, v = row["open"], row["high"], row["low"], row["close"], row["volume"]
        if any(pd.notna(x) and x <= 0 for x in (o, h, l, c)):
            records.append({"date": d, "ticker": t, "check": "price_above_zero", "detail": f"non-positive OHLC ({o}, {h}, {l}, {c})"})
        if pd.notna(v) and v < 0:
            records.append({"date": d, "ticker": t, "check": "volume_not_negative", "detail": f"negative volume ({v})"})
        if all(pd.notna(x) for x in (o, h, l, c)) and (l > o or l > c or h < o or h < c or l > h):
            records.append({"date": d, "ticker": t, "check": "ohlc_bounds", "detail": f"invalid bounds O={o} H={h} L={l} C={c}"})
    return pd.DataFrame(records, columns=["date", "ticker", "check", "detail"])


def find_weekend_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Identify rows whose date falls on a Saturday or Sunday."""
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker"])
    dts = pd.to_datetime(df["date"], errors="coerce")
    mask = dts.dt.day_of_week >= 5
    return df.loc[mask, ["date", "ticker"]].reset_index(drop=True)


def build_flags_log(
    df: pd.DataFrame,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
    max_gap_days: int = 7,
) -> pd.DataFrame:
    """Collect all Section 9 sanity-check flags in (date, ticker, check, detail) format."""
    cols = ["date", "ticker", "check", "detail"]
    if df.empty:
        return pd.DataFrame(columns=cols)

    entries: list[pd.DataFrame] = []

    ohlc = find_ohlc_violations(df)
    if not ohlc.empty:
        entries.append(ohlc)

    dups = df[df.duplicated(subset=["date", "ticker"], keep=False)]
    if not dups.empty:
        dup_log = dups[["date", "ticker"]].drop_duplicates().copy()
        dup_log["check"] = "one_row_per_date_ticker"
        dup_log["detail"] = "duplicate (date, ticker) row detected"
        entries.append(dup_log[cols])

    weekends = find_weekend_rows(df)
    if not weekends.empty:
        wk_log = weekends.copy()
        wk_log["check"] = "not_a_weekday"
        wk_log["detail"] = "weekend trading date (check special session e.g. Muhurat)"
        entries.append(wk_log[cols])

    gaps = find_missing_trading_days(df, max_gap_days=max_gap_days)
    if not gaps.empty:
        gap_log = pd.DataFrame(
            {
                "date": gaps["next_date"],
                "ticker": gaps["ticker"],
                "check": "missing_trading_days",
                "detail": gaps.apply(lambda r: f"gap of {int(r['gap_days'])} calendar days since {r['prev_date']}", axis=1),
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

    if not entries:
        return pd.DataFrame(columns=cols)
    return pd.concat(entries, ignore_index=True).sort_values(["date", "ticker", "check"]).reset_index(drop=True)


def validate_prices(
    df: pd.DataFrame,
    flags_path: Path | None = FLAGS_CSV_PATH,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
) -> dict:
    """Run validation checks, optionally write flags.csv, and return summary metrics."""
    flags = flag_anomalies(df, return_threshold=return_threshold)
    gaps = find_missing_trading_days(df)
    all_flags = build_flags_log(df, return_threshold=return_threshold)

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
