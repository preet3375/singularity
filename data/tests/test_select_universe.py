"""Unit tests for stratified NIFTY 500 universe selection."""

import pandas as pd

from data.select_universe import allocate_sector_counts, select_stratified_universe


def test_allocate_sector_counts_sums_to_target() -> None:
    counts = pd.Series({"Financial Services": 98, "Capital Goods": 69, "Textiles": 5, "Diversified": 1})
    alloc = allocate_sector_counts(counts, target_size=20)
    assert int(alloc.sum()) == 20
    assert alloc["Financial Services"] >= alloc["Capital Goods"] >= alloc["Textiles"]


def test_select_stratified_universe_is_reproducible() -> None:
    rows = []
    for i in range(60):
        rows.append({"Symbol": f"FIN{i:02d}", "Industry": "Financial Services", "Company Name": f"Fin {i}"})
    for i in range(40):
        rows.append({"Symbol": f"IT{i:02d}", "Industry": "Information Technology", "Company Name": f"IT {i}"})
    df = pd.DataFrame(rows)

    sel1, sum1 = select_stratified_universe(df, target_size=10, seed=42)
    sel2, sum2 = select_stratified_universe(df.sample(frac=1, random_state=99), target_size=10, seed=42)

    assert len(sel1) == 10
    assert sel1["Symbol"].tolist() == sel2["Symbol"].tolist()
    assert int(sum1.loc[sum1["sector"] == "Financial Services", "selected_count"].iloc[0]) == 6
    assert int(sum1.loc[sum1["sector"] == "Information Technology", "selected_count"].iloc[0]) == 4
    assert sum1.equals(sum2)
