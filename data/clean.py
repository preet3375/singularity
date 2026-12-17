"""Clean parsed data: remove duplicates, fix dtypes, and handle missing values."""

import pandas as pd

from data.config import STANDARD_COLUMNS

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close"]
NUMERIC_COLUMNS = PRICE_COLUMNS + ["volume"]


def clean_prices(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize types, drop invalid rows, deduplicate on (date, ticker), and sort."""
    if df.empty:
        return pd.DataFrame(columns=STANDARD_COLUMNS)

    out = df.copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    out["ticker"] = out["ticker"].astype(str).str.strip().str.upper()

    if "adj_close" not in out.columns:
        out["adj_close"] = out["close"]

    for col in NUMERIC_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    out = out.dropna(subset=["date", "ticker", "close"])
    out = out[(out["close"] > 0) & (out["ticker"] != "")]
    out["volume"] = out["volume"].fillna(0).round().astype("int64")

    out = (
        out.drop_duplicates(subset=["date", "ticker"], keep="last")
        .sort_values(["date", "ticker"])
        .reset_index(drop=True)
    )
    return out[STANDARD_COLUMNS]
