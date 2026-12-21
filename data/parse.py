"""Parse raw downloaded files (yfinance CSVs and NSE bhavcopy) into a standardized DataFrame."""

from pathlib import Path
import pandas as pd

from data.config import RAW_DIR, STANDARD_COLUMNS, STOCKS_DIR

COLUMN_ALIASES = {
    "Date": "date",
    "DATE": "date",
    "TIMESTAMP": "date",
    "TradDt": "date",
    "Open": "open",
    "OPEN": "open",
    "OpnPric": "open",
    "High": "high",
    "HIGH": "high",
    "HghPric": "high",
    "Low": "low",
    "LOW": "low",
    "LwPric": "low",
    "Close": "close",
    "CLOSE": "close",
    "ClsPric": "close",
    "Adj Close": "adj_close",
    "ADJ_CLOSE": "adj_close",
    "Volume": "volume",
    "VOLUME": "volume",
    "TOTTRDQTY": "volume",
    "TtlTradgVol": "volume",
    "Ticker": "ticker",
    "SYMBOL": "ticker",
    "TckrSymb": "ticker",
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


def parse_bhavcopy_csv(
    path: Path,
    tickers: list[str] | None = None,
    series: tuple[str, ...] = ("EQ", "BE", "BZ"),
) -> pd.DataFrame:
    """Parse an NSE bhavcopy CSV (UDIFF or legacy cm*bhav format) into STANDARD_COLUMNS."""
    df = pd.read_csv(path)
    series_col = "SctySrs" if "SctySrs" in df.columns else ("SERIES" if "SERIES" in df.columns else None)
    if series_col is not None:
        df[series_col] = df[series_col].astype(str).str.strip().str.upper()
        df = df[df[series_col].isin(series)].copy()

    df = df.rename(columns={k: v for k, v in COLUMN_ALIASES.items() if k in df.columns})
    if "ticker" in df.columns:
        df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
        if tickers is not None:
            allowed = {t.strip().upper() for t in tickers}
            # Resolve historical symbols before filtering (e.g. ZOMATO -> ETERNAL).
            # Only use unambiguous IDs from the same snapshot as the sampler.
            constituents = RAW_DIR / "nifty500_constituents.csv"
            if "ISIN" in df and constituents.exists():
                universe = pd.read_csv(constituents, usecols=["ISIN Code", "Symbol"])
                universe = universe.dropna().drop_duplicates("ISIN Code", keep=False)
                symbols = universe.set_index("ISIN Code")["Symbol"]
                current = df["ISIN"].astype("string").str.strip().map(symbols)
                df["ticker"] = df["ticker"].where(~current.isin(allowed), current)
            df = df[df["ticker"].isin(allowed)].copy()

    if "adj_close" not in df.columns and "close" in df.columns:
        df["adj_close"] = df["close"]

    if series_col is not None and not df.empty:
        # Prefer EQ when a symbol appears in multiple series on the same date
        rank = {s: i for i, s in enumerate(series)}
        df["_srs_rank"] = df[series_col].map(lambda s: rank.get(s, len(series)))
        df = df.sort_values("_srs_rank").drop_duplicates(subset=["date", "ticker"], keep="first")
        df = df.drop(columns=["_srs_rank"])

    missing = [c for c in STANDARD_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} missing required columns: {missing}")

    return df[STANDARD_COLUMNS].reset_index(drop=True)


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
