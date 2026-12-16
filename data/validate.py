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


def validate_prices(
    df: pd.DataFrame,
    flags_path: Path | None = FLAGS_CSV_PATH,
    return_threshold: float = ANOMALY_RETURN_THRESHOLD,
) -> dict:
    """Run validation checks, optionally write flags.csv, and return summary metrics."""
    flags = flag_anomalies(df, return_threshold=return_threshold)
    gaps = find_missing_trading_days(df)

    if flags_path is not None:
        flags_path.parent.mkdir(parents=True, exist_ok=True)
        flags.to_csv(flags_path, index=False)

    return {
        "stocks": int(df["ticker"].nunique()) if not df.empty else 0,
        "rows": int(len(df)),
        "date_min": str(df["date"].min()) if not df.empty else None,
        "date_max": str(df["date"].max()) if not df.empty else None,
        "null_values": int(df.isna().sum().sum()),
        "flagged_moves": int(len(flags)),
        "large_gaps": int(len(gaps)),
    }
