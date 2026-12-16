"""Fetch raw historical stock and corporate-action data."""

from datetime import date
from pathlib import Path
import pandas as pd
import yfinance as yf

from data.config import STOCKS_DIR


def download_stocks_yfinance(
    tickers: list[str],
    start: date | str,
    end: date | str,
    raw_dir: Path = STOCKS_DIR,
    save_raw: bool = True,
) -> pd.DataFrame:
    """Download OHLCV data for NSE tickers via yfinance and optionally save raw CSVs.

    Returns a combined raw DataFrame with standard column names.
    """
    if not tickers:
        return pd.DataFrame()

    raw_dir.mkdir(parents=True, exist_ok=True)
    symbols = [f"{t}.NS" for t in tickers]
    data = yf.download(
        symbols,
        start=start,
        end=end,
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )

    if data.empty:
        return pd.DataFrame()

    frames: list[pd.DataFrame] = []
    single_ticker = len(tickers) == 1 and not isinstance(data.columns, pd.MultiIndex)

    for ticker in tickers:
        sym = f"{ticker}.NS"
        try:
            df = data.copy() if single_ticker else data[sym].copy()
        except KeyError:
            continue

        if "Close" not in df.columns:
            continue
        df = df.dropna(subset=["Close"])
        if df.empty:
            continue

        if save_raw:
            df.to_csv(raw_dir / f"{ticker}.csv")

        df = df.reset_index().rename(
            columns={
                "Date": "date",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Adj Close": "adj_close",
                "Volume": "volume",
            }
        )
        df["ticker"] = ticker
        cols = ["date", "ticker", "open", "high", "low", "close", "adj_close", "volume"]
        available = [c for c in cols if c in df.columns]
        frames.append(df[available])

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)
