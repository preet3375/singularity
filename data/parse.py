"""Parse raw downloaded files into a standardized OHLCV DataFrame."""

from pathlib import Path
import pandas as pd

from data.config import STANDARD_COLUMNS, STOCKS_DIR

COLUMN_ALIASES = {
    "Date": "date",
    "DATE": "date",
    "TIMESTAMP": "date",
    "Open": "open",
    "OPEN": "open",
    "High": "high",
    "HIGH": "high",
    "Low": "low",
    "LOW": "low",
    "Close": "close",
    "CLOSE": "close",
    "Adj Close": "adj_close",
    "ADJ_CLOSE": "adj_close",
    "Volume": "volume",
    "VOLUME": "volume",
    "TOTTRDQTY": "volume",
    "Ticker": "ticker",
    "SYMBOL": "ticker",
}


def parse_raw_stock_csv(path: Path, ticker: str | None = None) -> pd.DataFrame:
    """Parse a single raw stock CSV file into the standard OHLCV schema."""
    df = pd.read_csv(path)
    df = df.rename(columns={k: v for k, v in COLUMN_ALIASES.items() if k in df.columns})

    if "ticker" not in df.columns:
        df["ticker"] = ticker or path.stem

    if "adj_close" not in df.columns and "close" in df.columns:
        df["adj_close"] = df["close"]

    missing = [c for c in STANDARD_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} missing required columns: {missing}")

    return df[STANDARD_COLUMNS].copy()


def parse_all_raw_stocks(raw_dir: Path = STOCKS_DIR, tickers: list[str] | None = None) -> pd.DataFrame:
    """Parse all raw stock CSVs in raw_dir into one standardized DataFrame."""
    if not raw_dir.exists():
        return pd.DataFrame(columns=STANDARD_COLUMNS)

    files = sorted(raw_dir.glob("*.csv"))
    if tickers is not None:
        allowed = set(tickers)
        files = [f for f in files if f.stem in allowed]

    if not files:
        return pd.DataFrame(columns=STANDARD_COLUMNS)

    frames = [parse_raw_stock_csv(f, ticker=f.stem) for f in files]
    return pd.concat(frames, ignore_index=True)
