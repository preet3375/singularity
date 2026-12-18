"""Unbiased, reproducible stratified random sampling of NIFTY 500 stocks by sector."""

import io
import math
from pathlib import Path
import numpy as np
import pandas as pd
import requests

from data.config import PROCESSED_DIR, RAW_DIR, TICKERS_FILE

NIFTY500_URL = "https://niftyindices.com/IndexConstituent/ind_nifty500list.csv"
RAW_NIFTY500_PATH = RAW_DIR / "nifty500_constituents.csv"
SECTOR_SUMMARY_PATH = PROCESSED_DIR / "universe_sectors.csv"
DEFAULT_TARGET_SIZE = 50
DEFAULT_SEED = 42


def fetch_nifty500(save_path: Path = RAW_NIFTY500_PATH) -> pd.DataFrame:
    """Download the official NIFTY 500 constituent list with sector classifications."""
    resp = requests.get(
        NIFTY500_URL,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20,
    )
    resp.raise_for_status()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    save_path.write_text(resp.text, encoding="utf-8")
    df = pd.read_csv(io.StringIO(resp.text))
    df["Symbol"] = df["Symbol"].astype(str).str.strip()
    df["Industry"] = df["Industry"].astype(str).str.strip()
    return df


def allocate_sector_counts(
    sector_counts: pd.Series,
    target_size: int = DEFAULT_TARGET_SIZE,
) -> pd.Series:
    """Allocate target_size stocks proportionally across sectors via largest-remainder."""
    total = int(sector_counts.sum())
    if total == 0:
        raise ValueError("No companies available for allocation.")

    exact_quotas = (sector_counts / total) * target_size
    floors = exact_quotas.apply(math.floor).astype(int)
    remainders = exact_quotas - floors

    deficit = target_size - int(floors.sum())
    if deficit > 0:
        # Break ties deterministically by sector name
        order = sorted(
            remainders.index,
            key=lambda s: (-remainders[s], s),
        )
        for sector in order[:deficit]:
            floors[sector] += 1

    return floors


def select_stratified_universe(
    df: pd.DataFrame,
    target_size: int = DEFAULT_TARGET_SIZE,
    seed: int = DEFAULT_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select target_size companies proportionally by Industry using a fixed random seed."""
    rng = np.random.default_rng(seed)

    # Sort deterministically before sampling so row order in source CSV never affects results
    ordered = df.sort_values(["Industry", "Symbol"]).reset_index(drop=True)
    sector_counts = ordered.groupby("Industry")["Symbol"].count()
    allocations = allocate_sector_counts(sector_counts, target_size=target_size)

    selected_frames: list[pd.DataFrame] = []
    summary_rows: list[dict] = []

    total = len(ordered)
    for sector in sorted(sector_counts.index):
        group = ordered[ordered["Industry"] == sector]
        n_total = len(group)
        n_pick = int(allocations[sector])
        pct = round(100.0 * n_total / total, 2)

        summary_rows.append(
            {
                "sector": sector,
                "nifty500_count": n_total,
                "nifty500_pct": pct,
                "selected_count": n_pick,
            }
        )

        if n_pick > 0:
            chosen_idx = rng.choice(group.index.to_numpy(), size=n_pick, replace=False)
            selected_frames.append(group.loc[sorted(chosen_idx)])

    selected_df = pd.concat(selected_frames, ignore_index=True).sort_values("Symbol").reset_index(drop=True)
    summary_df = pd.DataFrame(summary_rows)
    return selected_df, summary_df


def run_selection(
    target_size: int = DEFAULT_TARGET_SIZE,
    seed: int = DEFAULT_SEED,
    tickers_file: Path = TICKERS_FILE,
    summary_path: Path = SECTOR_SUMMARY_PATH,
    raw_path: Path = RAW_NIFTY500_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch NIFTY 500, perform stratified selection, and write tickers.txt + sector summary."""
    constituents = fetch_nifty500(save_path=raw_path)
    selected_df, summary_df = select_stratified_universe(
        constituents,
        target_size=target_size,
        seed=seed,
    )

    tickers_file.write_text("\n".join(selected_df["Symbol"].tolist()) + "\n", encoding="utf-8")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_df.to_csv(summary_path, index=False)
    return selected_df, summary_df


if __name__ == "__main__":
    selected, summary = run_selection()
    print(f"Selected {len(selected)} stocks (seed={DEFAULT_SEED}):")
    print(summary.to_string(index=False))
