# Guide 01 · Validation record

**Builder** Preet Patel · **Assigned independent validator** Divit Sambodhi

**Automated checks** 29 December 2026, Python 3.14.0, working tree based on `167ba70`. These results are Codex-assisted builder evidence. Independent review remains open.

Run from the repository root after installing the project dependencies.

```powershell
python -B -m pytest -p no:cacheprovider -v backtester/tests/test_guide01.py
python -m backtester.guide01.run --practice
python -m backtester.guide01.run --practice --fee-rate 0
python -m backtester.guide01.run
```

For a manual mutation, copy the [practice CSV](practice/lab_prices.csv) to a temporary file, change one condition and run `python -m backtester.guide01.run --practice --prices PATH_TO_COPY`. Start from the original again for each test. The [automated checks](../tests/test_guide01.py) also use temporary copies.

| Case | Expected | Observed from the team's program | Result |
| --- | --- | --- | --- |
| 0 · Unchanged | All five lines identical to expected.txt | [All eight fields matched every day](practice/actual.txt), final 1038.94 | Pass |
| A · Zero fee | 1040.00 | 1040.00, all fees zero | Pass |
| B · All opens and closes 100 | 999.00 | 999.00 after two fees of 0.50 | Pass |
| C · Final open 90 | Days 1–4 identical, final 939.04 | First four lines unchanged, final 939.04 | Pass |
| D · Third close 0 | Stop on the invalid price | Bad price on 2026-01-07 | Pass |
| E · Copy day 2 twice | Detect the duplicate before trading | Dates must be unique and oldest first at 2026-01-06 | Pass after guard |
| Own file | Final equity 9899.41 and zero shares | [9899.41 and zero shares](actual.txt) | Pass |

The original exercise describes an unguarded row counter selling a day early and ending at 993.99 under E. The team's lab checks order, uniqueness and count before replay. The general market loader still sorts general input as designed. Additional tests cover four and six dates, reversed order, a duplicate within five rows, invalid dates and prices, the header and insufficient cash after fees. A Windows encoding failure in the test fixture was fixed by explicitly writing UTF-8. **20 tests passed** after correction.

### Calculator check for the stock run

Buy 6 × ₹1,264.50 = ₹7,587.00. Sell 6 × ₹1,250.25 = ₹7,501.50.

₹10,000 + 6 × (₹1,250.25 − ₹1,264.50) − 0.001 × 6 × (₹1,264.50 + ₹1,250.25) = ₹9,899.4115, displayed as **₹9,899.41**. The minimum cash balance is ₹2,405.413.

### Independent review

Divit should record his own predictions before running each case, the tested commit, actual date, commands, observations, any fixes and his calculator result. Sign only after review.

| Case | Validator prediction | Observed | Decision |
| --- | --- | --- | --- |
| 0 | | | |
| A | | | |
| B | | | |
| C | | | |
| D | | | |
| E | | | |
| Stock | | | |

**Signature and date** Pending Divit Sambodhi.
