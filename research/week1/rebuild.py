"""Exercise the pinned pipeline without downloading fresh data or writing to data/."""
import gc
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd

from audit import OUT, PRICES, ROOT, read, save

REV = "167ba70c93bb6e7e8f9d6470dba139ab1df5f88d"


def replay(temp):
    archive = temp / "data.zip"
    subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), REV, "data"],
                   cwd=ROOT, check=True)
    with ZipFile(archive) as files:
        files.extractall(temp)
    sys.path.insert(0, str(temp))
    from data.clean import clean_prices
    from data.config import BHAVCOPY_DIR, RAW_DIR, load_tickers
    from data.parse import parse_all_raw_stocks, parse_bhavcopy_csv
    from data.reconcile import reconcile_with_bhavcopy
    from data.select_universe import select_stratified_universe
    from data.store import export_prices_csv, replace_snapshot
    from data.validate import validate_prices

    def local_report(day, tickers):
        return parse_bhavcopy_csv(BHAVCOPY_DIR / f"{day}.csv", tickers=tickers)

    def reconcile(actions):
        return reconcile_with_bhavcopy(clean_prices(raw), symbols,
                                       bhavcopy_fetcher=local_report, splits_df=actions)

    def differences(frame):
        joined = frame.set_index(["date", "ticker"]).sort_index()
        if not joined.index.equals(original.index):
            raise ValueError("Rebuild changed the set of keys")
        delta = (joined[original.columns] - original).abs()
        return delta.loc[(delta[["open", "high", "low", "close"]].max(axis=1) > 0.005)
                         | (delta.volume != 0)]

    symbols = load_tickers()
    selected, _ = select_stratified_universe(pd.read_csv(RAW_DIR / "nifty500_constituents.csv"))
    if list(selected.Symbol) != sorted(symbols):
        raise ValueError("Seed 42 selection differs")
    pinned = temp / "data/processed/prices.csv"
    if pinned.read_text() != PRICES.read_text():
        raise ValueError("Current prices differ from the review snapshot")
    original = pd.read_csv(pinned).set_index(["date", "ticker"]).sort_index()
    raw = parse_all_raw_stocks(tickers=symbols)
    before, _ = reconcile(None)
    changed = differences(before)
    actions = pd.read_csv(OUT / "actions.csv")
    actions["ratio"] = actions.numerator / actions.denominator
    rebuilt, stats = reconcile(actions)
    db = temp / "audit.db"
    replace_snapshot(rebuilt, actions, db)
    export_prices_csv(db, temp / "prices.csv")
    exported = pd.read_csv(temp / "prices.csv")
    after = differences(exported)
    report = validate_prices(exported, flags_path=temp / "flags.csv", pre_clean_df=raw)
    same_flags = read(temp / "flags.csv") == read(pinned.parent / "flags.csv")
    report.update(revision=REV, seed=42, reconciliation=stats, flags_match=same_flags,
                  differences_without_actions=len(changed), differences_with_actions=len(after),
                  independent_events=len(actions), original_events=len(read(pinned.with_suffix(".actions.csv"))))
    table = []
    for key in changed.index:
        raw_row = before.loc[(before.date == key[0]) & (before.ticker == key[1])].iloc[0]
        table.append(dict(date=key[0], ticker=key[1], raw_close=raw_row.close,
                          export_close=original.loc[key].close, raw_volume=raw_row.volume,
                          export_volume=original.loc[key].volume,
                          reconciled="no" if key in after.index else "yes"))
    if table:
        save("reconciled.csv", table)
    text = json.dumps(report, indent=2, sort_keys=True)
    (OUT / "rebuild.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    if len(after) or not same_flags:
        raise ValueError("Rebuild differences require review")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        try:
            replay(Path(folder))
        finally:
            # Release SQLite connection cycles before Windows removes the temporary DB.
            gc.collect()
