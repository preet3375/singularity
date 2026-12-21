"""Persist processed data and corporate action history to SQLite and export prices.csv."""

from math import isfinite
from pathlib import Path
import sqlite3
import pandas as pd

from data.config import CONTRACT_1_COLUMNS, DB_PATH, PRICES_CSV_PATH, STANDARD_COLUMNS
from data.clean import clean_prices

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS prices (
    date TEXT NOT NULL,
    ticker TEXT NOT NULL,
    open REAL,
    high REAL,
    low REAL,
    close REAL NOT NULL,
    adj_close REAL,
    volume REAL,
    PRIMARY KEY (date, ticker)
);
"""

CREATE_ACTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS applied_corporate_actions (
    date TEXT NOT NULL,
    ticker TEXT NOT NULL,
    ratio REAL NOT NULL,
    PRIMARY KEY (date, ticker)
);
"""

CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_prices_ticker_date ON prices (ticker, date);
"""

UPSERT_SQL = """
INSERT INTO prices (date, ticker, open, high, low, close, adj_close, volume)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(date, ticker) DO UPDATE SET
    open = excluded.open,
    high = excluded.high,
    low = excluded.low,
    close = excluded.close,
    adj_close = excluded.adj_close,
    volume = excluded.volume;
"""


def init_db(db_path: Path = DB_PATH) -> None:
    """Create the SQLite database, prices table, and corporate-action tracking table."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(CREATE_TABLE_SQL)
        conn.execute(CREATE_ACTIONS_TABLE_SQL)
        conn.execute(CREATE_INDEX_SQL)
        conn.commit()


def upsert_prices(df: pd.DataFrame, db_path: Path = DB_PATH) -> int:
    """Idempotently insert or update price rows in SQLite. Returns number of rows processed."""
    init_db(db_path)
    if df.empty:
        return 0

    ordered = df[STANDARD_COLUMNS]
    rows = list(ordered.itertuples(index=False, name=None))
    with sqlite3.connect(db_path) as conn:
        conn.executemany(UPSERT_SQL, rows)
        conn.commit()
    return len(rows)


def replace_snapshot(prices: pd.DataFrame, actions: pd.DataFrame, db_path: Path) -> None:
    """Install an already adjusted snapshot and its event history in one transaction."""
    if prices.empty:
        raise ValueError("Cannot replace a price snapshot with an empty download")
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM prices")
        conn.execute("DELETE FROM applied_corporate_actions")
        conn.executemany(UPSERT_SQL, prices[STANDARD_COLUMNS].itertuples(index=False, name=None))
        conn.executemany(
            "INSERT INTO applied_corporate_actions (date, ticker, ratio) VALUES (?, ?, ?)",
            actions[["date", "ticker", "ratio"]].itertuples(index=False, name=None),
        )


def get_applied_corporate_actions(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Return all corporate actions already applied to db_path."""
    if not db_path.exists():
        return pd.DataFrame(columns=["date", "ticker", "ratio"])
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(
            "SELECT date, ticker, ratio FROM applied_corporate_actions ORDER BY date, ticker", conn
        )


def apply_corporate_action_to_db(
    ticker: str,
    ex_date: str,
    ratio: float,
    db_path: Path = DB_PATH,
) -> bool:
    """Adjust all historical DB rows before ex_date once and record the action to prevent double-adjustments."""
    if not isfinite(ratio) or ratio <= 0 or ratio == 1.0:
        return False

    init_db(db_path)
    clean_ticker = str(ticker).strip().upper()
    clean_date = pd.to_datetime(ex_date).strftime("%Y-%m-%d")

    with sqlite3.connect(db_path) as conn:
        existing = conn.execute(
            "SELECT ratio FROM applied_corporate_actions WHERE date = ? AND ticker = ?;",
            (clean_date, clean_ticker),
        ).fetchone()
        if existing is not None:
            if existing[0] != ratio:
                raise ValueError(f"Conflicting split ratio for {clean_ticker} on {clean_date}")
            return False

        conn.execute(
            """
            UPDATE prices
            SET open = open / ?,
                high = high / ?,
                low = low / ?,
                close = close / ?,
                volume = volume * ?
            WHERE ticker = ? AND date < ?;
            """,
            (ratio, ratio, ratio, ratio, ratio, clean_ticker, clean_date),
        )
        conn.execute(
            "INSERT INTO applied_corporate_actions (date, ticker, ratio) VALUES (?, ?, ?);",
            (clean_date, clean_ticker, float(ratio)),
        )
        conn.commit()
    return True


def get_last_date(db_path: Path = DB_PATH) -> str | None:
    """Return the latest stored YYYY-MM-DD date in SQLite, or None if empty."""
    if not db_path.exists():
        return None
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute("SELECT MAX(date) FROM prices;")
        row = cur.fetchone()
        return row[0] if row and row[0] is not None else None


def load_prices(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Load all rows from SQLite ordered by (date, ticker)."""
    if not db_path.exists():
        return pd.DataFrame(columns=STANDARD_COLUMNS)
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(
            f"SELECT {', '.join(STANDARD_COLUMNS)} FROM prices ORDER BY date, ticker;",
            conn,
        )


def export_prices_csv(db_path: Path = DB_PATH, csv_path: Path = PRICES_CSV_PATH) -> pd.DataFrame:
    """Export the full SQLite prices table to prices.csv in Contract 1 format."""
    df = load_prices(db_path)
    # Also protect exports made from a database created before structural checks.
    if len(clean_prices(df)) != len(df):
        raise ValueError("Stored prices failed validation. Rebuild the snapshot before publishing.")
    contract_df = df[CONTRACT_1_COLUMNS].copy()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    contract_df.to_csv(csv_path, index=False)
    get_applied_corporate_actions(db_path).to_csv(csv_path.with_suffix(".actions.csv"), index=False)
    return contract_df
