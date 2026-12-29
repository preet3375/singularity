# Guide 02 validation

## Chintan Makvana · independent record pending

Before reading builder results, write a prediction for each case, then use the [commands](README.md) with its orders.txt. Compare every line with that folder's expected.txt. Record the first mismatch and reconstruct the book immediately before it.

Date ____ · tested commit ____ · Python version ____ · command ____

| Case | Prediction before run | Actual observations | Decision |
|---|---|---|---|
| Main | | | |
| empty | | | |
| no_cross | | | |
| fifo | | | |
| levels | | | |
| cancel | | | |
| sweep | | | |
| my_test | | | |

Funded partial fill, balances and cancellation ____  
Problems, fix revision, rerun and unchecked scope ____  
Signature and date ____

## Builder evidence · 2026-12-29

Divit Sambodhi's working tree on week1-qe, base df793db, CPython 3.14.3 on Windows. Codex-assisted execution. Local tests only. Horizon was unavailable.

| Run from repository root | Observed |
|---|---|
| `python -m pytest exchange -q` before edits | 93 passed in 2.08 s |
| `python -m pytest exchange -qs --durations=3` | 106 passed in 2.62 s, including all original tests |
| `python -m pytest -q exchange/tests/test_week1.py -k exact` | 8 passed in 0.05 s |
| `python -m pytest -q` | 360 passed in 7.01 s on final rerun |
| `python -m pytest -q exchange/validation/check_week1.py` | 5 separate checks passed in 1.85 s |

Before this change, the reported audit stopped at event 7 and lacked markets and my_test. The shared engine now expires market remainders and the isolated adapter retains used IDs. All eight CLI outputs matched line for line, including final OPEN ordering. The seven supplied pairs matched the original ZIP. The custom sell expired against asks only, then a second sell swept two bids. Replaying each fixture twice produced identical lines.

[Main output](actual.txt) has 14 lines. Five fills moved 17 shares. Value was 6 × 101 + 4 × 102 + 7 × 99 = ₹1,707. Volume-weighted mean was ₹100.4118. C cancelled two, F expired two, and only G remained bidding for one at ₹99.

Seed 302 took 0.41 s for 5,000 events including assertions. There were 2,690 limits, 1,246 markets, 1,064 cancellations and 2,049 trades. Each event checked positive and unique live limits, uncrossed quotes, paired equal fills, balances reconstructed from notifications, reservations and conservation of 4 billion paise and 4 million shares. No invariant failures. A separate 100-request concurrent retry with eight workers executed one trillion shares once and expired one. Other cases cover malformed input, FIFO removal, price boundaries, insufficient resources and rejection of a self-match behind another maker.

The initial data suite could not collect seven modules because pandas was missing. Installed requirements.txt into a temporary directory, pointed PYTHONPATH at the host temp installation and disabled external pytest plugin autoload for repository and cross-check runs. The default environment had also emitted an unrelated AnyIO pytest deprecation warning. No team implementation changes were needed for that setup issue.
