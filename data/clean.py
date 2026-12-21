"""Clean parsed data: remove duplicates, fix dtypes, and handle missing values."""

import numpy as np
import pandas as pd

from data.config import STANDARD_COLUMNS

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close"]
REQUIRED_OHLC = ["open", "high", "low", "close"]
NUMERIC_COLUMNS = PRICE_COLUMNS + ["volume"]


def clean_prices(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize types, drop invalid/incomplete OHLC rows, deduplicate on (date, ticker), and sort."""
    if df.empty:
        return pd.DataFrame(columns=STANDARD_COLUMNS)

    out = df.copy()
    out["date"] = pd.to_datetime(out["date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    out["ticker"] = out["ticker"].astype("string").str.strip().str.upper()

    if "adj_close" not in out.columns:
        out["adj_close"] = out["close"]

    for col in NUMERIC_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    # Drop rows with missing date, ticker, or any missing/non-positive OHLC price
    out = out.dropna(subset=["date", "ticker", *REQUIRED_OHLC])
    out = out[out["ticker"] != ""]
    for col in REQUIRED_OHLC:
        out = out[out[col] > 0]

    out["volume"] = out["volume"].astype("float64")
    valid = (
        np.isfinite(out[REQUIRED_OHLC + ["volume"]]).all(axis=1)
        & out["open"].between(out["low"], out["high"])
        & out["close"].between(out["low"], out["high"])
        & (out["volume"] >= 0)
    )
    out = out.loc[valid]

    out = (
        out.drop_duplicates(subset=["date", "ticker"], keep="last")
        .sort_values(["date", "ticker"])
        .reset_index(drop=True)
    )
    return out[STANDARD_COLUMNS]
