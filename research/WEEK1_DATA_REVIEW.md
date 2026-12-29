# Week 1 data review · 50 stocks

**Decision on 29 December 2026 — hold for corrections.** The 20 sampled rows agree numerically with NSE after adjustment. The series rule, a rights adjustment and missing historical events still need action. This is a Codex-assisted technical check prepared for Preet Patel. No personal sign-off is claimed.

The original worksheet at `e949752` and the tested revision `167ba70` have the same data tree `78dbe2e` and [price export](../data/processed/prices.csv) blob `35b92a8`. The review excludes later updates on member1. See the [independent reference comparisons](results/week1/sample.csv) for every raw field, factor, difference and source. The [input manifest](results/week1/sources.csv) records the URLs and file hashes. The sample dates are separate from the pipeline's saved bhavcopy repair dates.

## Decision and actions for Chintan

1. **Review the instrument series.** The Git and Data Guide requests EQ. The parser prefers EQ and allows BE or BZ. The seed-606 sample contains 19 EQ rows and one BE row, TTML on 25 November 2022. Three weekend records are also BE, JPPOWER and TATAINVEST on 2 March 2024 and TATAINVEST on 18 May 2024. The numbers agree. Document the series choice and enforce the agreed rule before export. Check the rest of the universe for similar cases. If excluding BE, flag the resulting gaps.
2. **Resolve THANGAMAYL on 1–10 February 2025.** [Ten-session comparison](results/week1/rights.csv). On 1 February, NSE shows close ₹1,819.80 and volume 17,360. The export shows ₹1,763.08667 and 17,918. All seven pre-event sessions from 1 through 10 February fit a rights adjustment, while 31 January and 11–12 February match NSE directly. The [issuer notice](https://nsearchives.nseindia.com/corporate/THANGAMAYL_25022025143754_RIadvtintimation.pdf) specifies two shares per fifteen at ₹1,400 with an 11 February record date. Using the 10 February close, the divisor is 17 × 1,904.50 / (15 × 1,904.50 + 2 × 1,400) = 1.03216705. Prices divided by this factor and whole volumes truncated after multiplication reproduce the seven rows. This is a diagnostic fit. Confirm the vendor basis, apply a consistent policy across the boundary and retest. Applying a second factor blindly would compound the problem.
3. **Retain the historical adjustment inputs.** [Rebuild results](results/week1/rebuild.json). The shipped action ledger is empty. Without events, 37 reconciled records differ. Using [14 NSE splits and bonuses](results/week1/actions.csv) in the isolated replay resolves [all 37 differences](results/week1/reconciled.csv). Keep a dated action ledger with the snapshot. The review output is separate from production data.
4. **Document adjusted volume precision.** Three NBCC volumes end in 0.5 after the 1:2 bonus adjustment on 12 November 2023, 20 January 2024 and 2 March 2024 data. Keep the original integer share counts available alongside the adjusted values. Confirm the expected submission convention before rounding.

## Coverage and checks

- **Structure.** 50 stocks selected from the saved constituent list using seed 42. The seven-column loader accepted all 59,762 rows, with no duplicate keys, invalid bounds, negative volumes or zero volumes. The snapshot is subject to survivorship bias.
- **Calendar.** [All 50 series](results/week1/coverage.csv) match the 1,241-session window after listing dates. The NIFTY 50 history provides 1,240 observations. The [2 March 2024 NSE report](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_02032024.csv) confirms the additional session. FIVESTAR, RRKABEL, HEXT and ATHERENERG begin on their listing dates. The symbol history accounts for ZOMATO/ETERNAL and NBVENTURES/NAVA.
- **Flags.** [All 388 dispositions](results/week1/flags.csv) include date, ticker, check and action. All 340 weekend observations have NSE session evidence. Of these, 339 match on the split/bonus basis and one led to the THANGAMAYL inquiry. All 46 long gaps end on 18 April 2022. No index sessions fall between 13 and 18 April. Keep these gaps unfilled.
- **Large moves.** The [surrounding closes](results/week1/spot_checks.csv) match NSE. ATGL on 30 January 2023 fell from ₹2,928 to ₹2,342.40, exactly 20%. Vendor precision pushes the computed decline just over the strict threshold. ASTERDM on 23 April 2024 fell from ₹513.35 to ₹399.50. The [company reported a ₹118 special dividend](https://nsearchives.nseindia.com/annual_reports/AR_24846_ASTERDM_2023_2024_0608202423326.pdf#page=40). Retain the raw price return and disclose the dividend. Do not treat it as a split.

## Worked bonus check

The [Inox Wind annual report](https://nsearchives.nseindia.com/annual_reports/AR_28518_INOXWIND_2024_2025_A_6941985_04092025235512.pdf#page=77) confirms a 3:1 bonus. The [NSE 2024 event report](https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date=01-01-2024&to_date=31-12-2024) lists 24 May as the ex-date. The factor is (1 + 3) / 1 = 4.

- [23 May](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_23052024.csv) raw O/H/L/C was 604.65 / 629 / 601 / 605.15. Dividing by four gives 151.1625 / 157.25 / 150.25 / 151.2875. Volume 1,157,212 × 4 = 4,628,848. The exported close is 151.2875061 and volume matches exactly.
- [24 May](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_24052024.csv) raw O/H/L/C was 160 / 166.40 / 157 / 165 on 9,291,096 shares. No scaling applies. All fields match within tolerance. The two dates show one adjustment on the earlier bar and none on the ex-date.

## Verify the sample

Python 3.14, from the repository root, reproduces the draw in date and ticker
order. The loader rejects duplicate keys.

```python
from random import Random
from backtester.data_loader import load_prices

bars = load_prices("data/processed/prices.csv")
for bar in Random(606).sample(bars, 20):
    print(bar)
```

Each price must agree within ₹0.005. Volume must match exactly. The factor divides raw OHLC and multiplies raw volume. Series eligibility is assessed separately. The [sample results](results/week1/sample.csv) retain the unrounded differences.

| # | NSE report | Ticker | Open | High | Low | Close | Volume | Reviewer notes |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | [2026-01-12](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_12012026.csv) | HEXT | 725.0 | 732.0 | 710.4500122070312 | 730.0999755859375 | 213126.0 |EQ · ×1 · OHLCV match |
| 2 | [2026-10-19](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_19102026.csv) | M&MFIN | 313.79998779296875 | 315.25 | 302.0 | 304.8999938964844 | 2332226.0 |EQ · ×1 · OHLCV match |
| 3 | [2022-04-18](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_18042022.csv) | INDIACEM | 223.4499969482422 | 225.9499969482422 | 215.39999389648438 | 216.85000610351562 | 2855244.0 |EQ · ×1 · OHLCV match |
| 4 | [2024-01-05](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_05012024.csv) | SARDAEN | 253.8000030517578 | 255.0 | 248.0 | 251.14999389648438 | 247534.0 |EQ · ×1 · OHLCV match |
| 5 | [2025-09-02](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_02092025.csv) | ASTRAL | 1407.300048828125 | 1428.699951171875 | 1394.9000244140625 | 1417.9000244140625 | 598869.0 |EQ · ×1 · OHLCV match |
| 6 | [2024-05-30](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_30052024.csv) | MRF | 128000.0 | 128002.5 | 125050.0 | 125466.046875 | 8549.0 |EQ · ×1 · OHLCV match |
| 7 | [2025-08-19](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_19082025.csv) | NAVA | 579.5 | 596.1500244140625 | 576.0 | 592.0999755859375 | 410356.0 |EQ · ×1 · OHLCV match |
| 8 | [2023-12-12](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_12122023.csv) | USHAMART | 309.0 | 311.8500061035156 | 283.0 | 288.8500061035156 | 1631602.0 |EQ · ×1 · OHLCV match |
| 9 | [2022-09-23](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_23092022.csv) | ASTERDM | 250.89999389648438 | 253.0 | 237.0 | 239.3000030517578 | 642063.0 |EQ · ×1 · OHLCV match |
| 10 | [2024-07-09](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_09072024.csv) | SHYAMMETL | 712.9500122070312 | 721.0 | 700.9000244140625 | 701.8499755859375 | 799976.0 |EQ · ×1 · OHLCV match |
| 11 | [2024-08-20](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_20082024.csv) | TECHM | 800.5 | 816.8250122070312 | 797.625 | 814.2999877929688 | 4884562.0 |EQ · ×2 · OHLCV match |
| 12 | [2024-07-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08072024.csv) | AVANTIFEED | 614.7999877929688 | 615.0 | 597.0999755859375 | 601.0999755859375 | 339921.0 |EQ · ×1 · OHLCV match |
| 13 | [2022-11-25](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25112022.csv) | TTML | 99.94999694824219 | 102.0999984741211 | 98.19999694824219 | 100.30000305175781 | 1034071.0 |BE · ×1 · OHLCV match · review series |
| 14 | [2025-09-03](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_03092025.csv) | NH | 1774.800048828125 | 1820.0 | 1757.0 | 1809.199951171875 | 284953.0 |EQ · ×1 · OHLCV match |
| 15 | [2026-11-17](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_17112026.csv) | RKFORGE | 790.4000244140625 | 804.0 | 777.3499755859375 | 782.2000122070312 | 1029524.0 |EQ · ×1 · OHLCV match |
| 16 | [2022-12-28](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_28122022.csv) | INOXWIND | 27.450000762939453 | 27.5625 | 26.75 | 26.9375 | 1385460.0 |EQ · ×4 · OHLCV match |
| 17 | [2025-08-07](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_07082025.csv) | SBILIFE | 1835.0 | 1863.0999755859375 | 1835.0 | 1861.0999755859375 | 742694.0 |EQ · ×1 · OHLCV match |
| 18 | [2023-09-05](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_05092023.csv) | KAJARIACER | 1469.0 | 1495.0 | 1465.0 | 1475.1500244140625 | 146101.0 |EQ · ×1 · OHLCV match |
| 19 | [2022-01-25](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25012022.csv) | THANGAMAYL | 655.0 | 672.5 | 654.25 | 669.4500122070312 | 9644.0 |EQ · ×2 · OHLCV match |
| 20 | [2026-09-03](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_03092026.csv) | SBILIFE | 1724.9000244140625 | 1741.9000244140625 | 1708.9000244140625 | 1715.0 | 648581.0 |EQ · ×1 · OHLCV match |

## Reproduce the audit

Use the root project's Python 3.14 environment with dependencies installed. From the repository root run the following commands.

```powershell
python -B research/week1/sources.py
python -B research/week1/audit.py
python -B research/week1/rebuild.py
python -B -m pytest -p no:cacheprovider -q data/tests
```

The [fetcher](week1/sources.py) downloads public NSE reports, reusing any existing Task 06 files by name. Raw downloads stay local. Run it once with network access. The [comparison](week1/audit.py) then works offline and regenerates the review tables. It prints HOLD for known discrepancies and fails on a changed finding. Compare regenerated hashes to the recorded manifest because listings, symbols and historical reports can change.

The [rebuild](week1/rebuild.py) extracts the pinned data tree to a temporary directory, regenerates the stock selection and uses its saved yfinance files and cached bhavcopies. It runs cleaning, reconciliation, SQLite storage, export and flag validation. It substitutes the independent event list for the missing history and skips the live rolling download. All keys and values agree at the stated tolerances and the flag records match. A matching replay can reproduce upstream vendor problems, including the rights window.

The four archived review checks concern a different 65-stock snapshot. Keep them separate. A different teammate must review Preet's own changes in PR #6. Record actual human decisions in the [root log](../VALIDATION.md#member-2-week-1-follow-up).
