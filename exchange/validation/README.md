# Member 3 review of Preet's Week 1 work

2026-12-29 · CPython 3.14.3 · Codex-assisted automated evidence for Divit Sambodhi. Personal sign-off remains open. Both fetched PR heads matched the merged second parents. The tested base was df793db. PR #15 was 1fa1acd and the data tree was unchanged from PR #6 at 67d95b2.

Run from the root with requirements.txt installed. The [separate checks](check_week1.py) use temporary inputs and SQLite files. They are outside default discovery so the exchange-only tests can run without pandas.

```powershell
python -m pytest -v exchange/validation/check_week1.py
python -m backtester.guide01.run --practice
python -m backtester.guide01.run --practice --fee-rate 0
python -m backtester.guide01.run
```

## Guide 01

Compared the practice CSV and expected lines with Singularity_Week1_Lab.zip. The CLI matched all five original lines. Starting each mutation from the unchanged CSV produced these results.

| Check | Expected | Observed | Result |
|---|---|---|---|
| Baseline | 1038.94 | 1038.94, all eight columns matched daily | Pass |
| A | 1040.00 | 1040.00 with zero fees | Pass |
| B | 999.00 | 999.00, zero returns | Pass |
| C | 939.04 | 939.04, lines 1–4 identical | Pass |
| D | Reject third close of zero | Bad price on 2026-01-07 | Pass |
| E | Reject duplicated day two | Dates must be unique and oldest first at 2026-01-06 | Pass |
| Other inputs | Reject | Reversed dates, duplicate within five, four and six rows, and ₹510 available for a ₹510.51 purchase all rejected | Pass |

Recomputed both ledgers from signed cash flows and closing marks, checking dates, quantities, fees, cash, equity, simple percentage change and natural-log return. The fixed plan trades at predetermined opens. A changed last open left earlier rows unchanged. The provisional ICICIBANK opens and closes for 21–25 October 2024 matched the processed export to two decimals. Preet must confirm the Week 0 ticker.

Independent automated calculation using unrounded fees of ₹7.587 and ₹7.5015 gives 10000 + 6 × (1250.25 − 1264.50) − 0.001 × 6 × (1264.50 + 1250.25) = ₹9,899.4115. The [submitted output](../../backtester/guide01/actual.txt) shows ₹9,899.41 with zero holdings. Divit still needs his own calculator record.

## Main engine

Synthetic Q sessions on 2, 3 and 6 January 2025 had prices 101, 104 and 120. Open histories contained respectively no closes, 101, then 101 and 104. Changing the last price to 45 preserved the first two session results. A 57% target on ₹1,000 at 101 produced five shares. With 25 bps adverse slippage and 10 bps fees, the next opens bought at 104.26 and sold at 119.70. Fees were 0.5213 and 0.5985. Final cash and equity both equalled 1076.0802. Missing the next opening bar rejected the order once. A missing held close stopped valuation.

## Data fixes

A synthetic historical ZOMATO report mapped by ISIN to ETERNAL, excluded a BL row and restored EQ volume 600. Impossible highs, negative volumes, infinite opens and zero lows were discarded. A 2-for-1 split changed 100 and 600 to 50 and 1200. Export and fresh database seeding preserved the action, replay skipped it, and a conflicting ratio raised an error. A separate local CSV scan found 59,762 unique date/ticker pairs in 59,762 rows with finite, positive OHLC in range and finite nonnegative volume. Live downloads and scheduled CI were outside this offline run.

All five checks passed. No implementation failure to report to Preet. Divit should record his own predictions before rerunning, compare each observation, confirm the calculator result and enter the actual revision, date and decision in the team's validation records. No signature is supplied here.
