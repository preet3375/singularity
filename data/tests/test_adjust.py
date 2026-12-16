"""Unit tests for corporate action adjustments (e.g. 1:5 split must not look like an 80% crash)."""

import pandas as pd

from data.adjust import apply_split_adjustments
from data.validate import flag_anomalies


def test_one_to_five_split_does_not_look_like_crash() -> None:
    prices = pd.DataFrame(
        [
            {"date": "2026-01-09", "ticker": "TATA", "open": 500.0, "high": 510.0, "low": 495.0, "close": 500.0, "adj_close": 100.0, "volume": 1000.0},
            {"date": "2026-01-10", "ticker": "TATA", "open": 100.0, "high": 102.0, "low": 98.0, "close": 100.0, "adj_close": 100.0, "volume": 5000.0},
        ]
    )
    splits = pd.DataFrame([{"date": "2026-01-10", "ticker": "TATA", "ratio": 5.0}])

    # Before adjustment, this looks like an -80% crash
    assert len(flag_anomalies(prices, return_threshold=0.20)) == 1

    adjusted = apply_split_adjustments(prices, splits)
    assert adjusted.loc[0, "close"] == 100.0
    assert adjusted.loc[0, "volume"] == 5000.0
    assert len(flag_anomalies(adjusted, return_threshold=0.20)) == 0
