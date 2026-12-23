# Member 2 · Personal verification worksheet

**Unsigned.** Snapshot `b87d796` · draw seed `606` · 20 distinct date/ticker pairs.
The assistant ran the comparisons. Only Member 2 should fill the checkboxes,
notes and decision below. A checked row means reviewed, even if an issue remains.

## Verify a genuine corporate action

Use [NSE circular 64621](https://nsearchives.nseindia.com/content/circulars/FAOP64621.pdf)
and the **RELIANCE, EQ** rows in the [25 October report](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25102024.csv)
and [28 October report](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_28102024.csv).
The ex-date is **28 October 2024**. A 1:1 bonus gives one additional share per old share.

| Session | Open ₹ | High ₹ | Low ₹ | Close ₹ | Volume |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oct 25, raw NSE | 2687.00 | 2688.70 | 2644.00 | 2655.70 | 9,298,748 |
| Oct 25, your adjusted result | ____ | ____ | ____ | ____ | ____ |
| Oct 28, raw NSE | 1337.00 | 1353.00 | 1322.10 | 1334.35 | 10,824,350 |

- [ ] Compute the factor from the circular. Divide pre-event prices by the factor and multiply volume by it. Leave the ex-date row unchanged.
- [ ] Compare with [the two RELIANCE rows](results/actions.csv). Record your differences here ______________
- [ ] Separate arithmetic control for a **5-for-1** split. ₹500 ÷ 5 = ₹100 and 200 × 5 = 1,000. This example is synthetic.

## Check the 20 sampled rows

Open each date link. Match the **EQ** series, symbol and internal `DATE1`.
Compare all four prices and traded shares with the same number in
[comparisons.csv](results/comparisons.csv). Use `CLOSE_PRICE` and `TTL_TRD_QNTY`,
excluding last price, delivery quantity and dividend-adjusted close. The full CSV
includes raw values, adjusted reference and signed differences for all five fields.
Table values below are the comparable **NSE reference**, not the export.

| # | NSE file | Ticker | Close ₹ | Volume | Basis | Checked | Notes |
| ---: | --- | --- | ---: | ---: | --- | :---: | --- |
| 1 | [2022-05-31](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_31052022.csv) | PIDILITIND | 1122.70 | 1880158 | Bonus ×2 | ☐ | |
| 2 | [2024-12-02](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_02122024.csv) | AMBUJACEM | 538.80 | 3153526 | Direct | ☐ | |
| 3 | [2025-07-01](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_01072025.csv) | ITC | 415.10 | 13670465 | Direct | ☐ | |
| 4 | [2024-10-24](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_24102024.csv) | COALINDIA | 477.25 | 5045880 | Direct | ☐ | |
| 5 | [2023-01-11](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_11012023.csv) | UPL | 717.80 | 1400355 | Direct | ☐ | |
| 6 | [2025-08-28](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_28082025.csv) | ONGC | 233.39 | 13870643 | Direct | ☐ | |
| 7 | [2025-10-29](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_29102025.csv) | BERGEPAINT | 545.05 | 135812 | Direct | ☐ | |
| 8 | [2025-08-25](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25082025.csv) | BANKBARODA | 241.08 | 6139415 | Direct | ☐ | |
| 9 | [2023-04-13](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_13042023.csv) | TATASTEEL | 107.50 | 34880922 | Direct | ☐ | |
| 10 | [2023-06-01](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_01062023.csv) | HAVELLS | 1331.90 | 1247361 | Direct | ☐ | |
| 11 | [2024-06-04](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_04062024.csv) | HCLTECH | 1303.55 | 5447244 | Direct | ☐ | |
| 12 | [2022-02-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08022022.csv) | AXISBANK | 798.55 | 12300670 | Direct | ☐ | |
| 13 | [2024-09-04](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_04092024.csv) | AXISBANK | 1177.70 | 6527941 | Direct | ☐ | |
| 14 | [2025-04-30](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_30042025.csv) | UPL | 669.90 | 1402279 | Direct | ☐ | |
| 15 | [2024-09-18](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_18092024.csv) | ITC | ≈488.53507 | 5638730 | **Open · provisional** | ☐ | |
| 16 | [2022-09-27](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_27092022.csv) | UPL | 677.70 | 1199827 | Direct | ☐ | |
| 17 | [2025-02-14](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_14022025.csv) | ONGC | 230.50 | 8065352 | Direct | ☐ | |
| 18 | [2022-09-09](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_09092022.csv) | CIPLA | 1058.30 | 1092235 | Direct | ☐ | |
| 19 | [2025-05-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08052025.csv) | BAJAJ-AUTO | 7724.50 | 461725 | Direct | ☐ | |
| 20 | [2026-05-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08052026.csv) | POWERGRID | 313.95 | 7929393 | Direct | ☐ | |

- **1** · [PIDILITIND bonus circular](https://nsearchives.nseindia.com/content/circulars/FAOP70276.pdf).
  Before 23 September 2025 divide prices by 2 and multiply volume by 2.
  ₹2,245.40 and 940,079 shares become ₹1,122.70 and 1,880,158.
- **15** · [ITC demerger notice](https://nsearchives.nseindia.com/web/sites/default/files/2024-12/ind_prs30122024.pdf).
  Raw NSE close ₹507.35 and volume 5,429,619 versus export ₹488.5350341796875
  and 5,638,729. The January 3 estimate in [the issue log](ISSUES.md) leaves
  a one-share discrepancy. Obtain the vendor rule before accepting this basis.
- For the other 18 rows compare the original prices and volume directly.
  Local check uses absolute OHLC differences ≤ ₹0.005 per field and exact volume.
  A tolerance match does not establish that corporate-action treatment is complete.

## Member 2 only

Rows personally checked ____ / 20 · Adjustment checked ____ · Outstanding issues __________

Decision ____________________   Date ______________   Signature ____________________
