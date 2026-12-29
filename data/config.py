"""Configuration for the Singularity data pipeline (paths, date range, request pacing)."""

from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
BHAVCOPY_DIR = RAW_DIR / "bhavcopy"
STOCKS_DIR = RAW_DIR / "stocks"
CORPORATE_ACTIONS_DIR = RAW_DIR / "corporate_actions"
PROCESSED_DIR = DATA_DIR / "processed"

TICKERS_FILE = DATA_DIR / "tickers.txt"
CORPORATE_ACTIONS_FILE = DATA_DIR / "corporate_actions.csv"
DB_PATH = PROCESSED_DIR / "singularity.db"
PRICES_CSV_PATH = PROCESSED_DIR / "prices.csv"
FLAGS_CSV_PATH = PROCESSED_DIR / "flags.csv"

LOOKBACK_DAYS = 365 * 5 + 2
REQUEST_DELAY_SECONDS = 0.5
ANOMALY_RETURN_THRESHOLD = 0.20
MAX_CALENDAR_GAP_DAYS = 4
CONTRACT_1_COLUMNS = ["date", "ticker", "open", "high", "low", "close", "volume"]
STANDARD_COLUMNS = ["date", "ticker", "open", "high", "low", "close", "adj_close", "volume"]

CONFIRMED_SPECIAL_SESSIONS = (
    "2023-11-12",
    "2024-01-20",
    "2024-03-02",
    "2024-05-18",
    "2026-02-01",
    "2026-11-08",
)
CONFIRMED_HOLIDAYS = ("2026-01-15",)
VENDOR_RIGHTS_REPAIR_WINDOWS = (
    ("THANGAMAYL", "2025-02-01", "2025-02-10"),
)


def default_date_range(today: date | None = None) -> tuple[date, date]:
    """Return (start_date, end_date_exclusive) for a full 5-year historical build."""
    ref = today or date.today()
    return ref - timedelta(days=LOOKBACK_DAYS), ref + timedelta(days=1)


def load_tickers(tickers_file: Path = TICKERS_FILE) -> list[str]:
    """Read non-empty, non-comment NSE ticker symbols from tickers.txt."""
    lines = tickers_file.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def load_corporate_actions(actions_file: Path = CORPORATE_ACTIONS_FILE):
    """Load the verified historical split/bonus ledger as a DataFrame."""
    import pandas as pd

    if not actions_file.exists():
        return pd.DataFrame(columns=["date", "ticker", "ratio"])
    df = pd.read_csv(actions_file)
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker", "ratio"])
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    df["ratio"] = df["ratio"].astype(float)
    return df[["date", "ticker", "ratio"]].drop_duplicates(subset=["date", "ticker"]).reset_index(drop=True)
