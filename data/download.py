"""Fetch raw historical stock, NSE bhavcopy, and corporate-action data."""

from datetime import date
import io
from pathlib import Path
import zipfile
import pandas as pd
import requests
import yfinance as yf

from data.config import BHAVCOPY_DIR, STANDARD_COLUMNS, STOCKS_DIR
from data.parse import parse_bhavcopy_csv

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def create_nse_session() -> requests.Session:
    """Create an HTTP session with NSE-compatible headers and warm cookies."""
    session = requests.Session()
    session.headers.update(NSE_HEADERS)
    try:
        session.get("https://www.nseindia.com", timeout=10)
    except requests.RequestException:
        pass
    return session


def download_nse_bhavcopy(
    trading_date: date,
    tickers: list[str] | None = None,
    bhavcopy_dir: Path = BHAVCOPY_DIR,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """Download (or read cached) NSE bhavcopy for trading_date. Returns empty DataFrame on 404/holiday."""
    bhavcopy_dir.mkdir(parents=True, exist_ok=True)
    cached_csv = bhavcopy_dir / f"{trading_date:%Y-%m-%d}.csv"
    if cached_csv.exists():
        return parse_bhavcopy_csv(cached_csv, tickers=tickers)

    http = session or create_nse_session()
    mon = trading_date.strftime("%b").upper()
    urls = [
        f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{trading_date:%Y%m%d}_F_0000.csv.zip",
        f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{trading_date:%Y}/{mon}/cm{trading_date:%d}{mon}{trading_date:%Y}bhav.csv.zip",
    ]

    for url in urls:
        try:
            resp = http.get(url, timeout=15)
        except requests.RequestException:
            continue
        if resp.status_code != 200:
            continue

        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            member_name = zf.namelist()[0]
            raw_bytes = zf.read(member_name)
        cached_csv.write_bytes(raw_bytes)
        return parse_bhavcopy_csv(cached_csv, tickers=tickers)

    return pd.DataFrame(columns=STANDARD_COLUMNS)


def download_stocks_yfinance(
    tickers: list[str],
    start: date | str,
    end: date | str,
    raw_dir: Path = STOCKS_DIR,
    save_raw: bool = True,
) -> pd.DataFrame:
    """Download OHLCV data for NSE tickers via yfinance and optionally save raw CSVs."""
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
        available = [c for c in STANDARD_COLUMNS if c in df.columns]
        frames.append(df[available])

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def download_splits_yfinance(tickers: list[str]) -> pd.DataFrame:
    """Fetch historical stock split/bonus ratios for tickers from yfinance."""
    records: list[dict] = []
    for ticker in tickers:
        try:
            splits = yf.Ticker(f"{ticker}.NS").splits
        except Exception:
            continue
        if splits is None or splits.empty:
            continue
        for dt, ratio in splits.items():
            if float(ratio) > 0 and float(ratio) != 1.0:
                records.append(
                    {
                        "date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
                        "ticker": ticker,
                        "ratio": float(ratio),
                    }
                )
    if not records:
        return pd.DataFrame(columns=["date", "ticker", "ratio"])
    return pd.DataFrame(records).drop_duplicates(subset=["date", "ticker"]).reset_index(drop=True)
