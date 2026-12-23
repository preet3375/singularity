"""Adjust historical prices and volumes for stock splits and bonus issues."""

import pandas as pd

PRICE_COLS_TO_ADJUST = ["open", "high", "low", "close"]


def apply_split_adjustments(
    df: pd.DataFrame,
    splits_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Adjust OHLC prices and volume prior to each split/bonus ex-date.

    `splits_df` must contain columns: `date` (ex-date YYYY-MM-DD), `ticker`, `ratio`.
    For a 1:5 stock split (1 share becomes 5), `ratio` is 5.0: pre-split prices are
    divided by 5.0 and pre-split volumes are multiplied by 5.0.
    """
    if df.empty or splits_df is None or splits_df.empty:
        return df.copy()

    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    for col in [*PRICE_COLS_TO_ADJUST, "volume"]:
        if col in out:
            out[col] = out[col].astype("float64")

    splits = splits_df.copy()
    splits["date"] = pd.to_datetime(splits["date"]).dt.strftime("%Y-%m-%d")
    splits["ticker"] = splits["ticker"].astype(str).str.strip().str.upper()

    for _, row in splits.iterrows():
        ratio = float(row["ratio"])
        if ratio <= 0 or ratio == 1.0:
            continue
        mask = (out["ticker"] == row["ticker"]) & (out["date"] < row["date"])
        for col in PRICE_COLS_TO_ADJUST:
            if col in out.columns:
                out.loc[mask, col] = out.loc[mask, col] / ratio
        if "volume" in out.columns:
            out.loc[mask, "volume"] = out.loc[mask, "volume"] * ratio

    return out
