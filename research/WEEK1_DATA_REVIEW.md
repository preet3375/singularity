# Week 1 data review at `e949752`

**Pending independent review.** Prepared on 2026-12-27. The values below
come from the [export](../data/processed/prices.csv), Git blob `35b92a8`.
They are the values to check. The NSE links are candidate references and
have not been verified for this draw. Use the pinned revision if prices change.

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

For each row verify the internal date, EQ series and historical symbol.
Use NSE open, high, low, close and total traded quantity. Check adjustments
on the same basis as the export. Record the source, factor, differences and
decision in the last column or link a detailed result. If a report was already
used to repair the export, seek an independent source for that row.

| # | NSE report | Ticker | Open | High | Low | Close | Volume | Reviewer notes |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | [2026-01-12](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_12012026.csv) | HEXT | 725.0 | 732.0 | 710.4500122070312 | 730.0999755859375 | 213126.0 | |
| 2 | [2026-10-19](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_19102026.csv) | M&MFIN | 313.79998779296875 | 315.25 | 302.0 | 304.8999938964844 | 2332226.0 | |
| 3 | [2022-04-18](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_18042022.csv) | INDIACEM | 223.4499969482422 | 225.9499969482422 | 215.39999389648438 | 216.85000610351562 | 2855244.0 | |
| 4 | [2024-01-05](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_05012024.csv) | SARDAEN | 253.8000030517578 | 255.0 | 248.0 | 251.14999389648438 | 247534.0 | |
| 5 | [2025-09-02](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_02092025.csv) | ASTRAL | 1407.300048828125 | 1428.699951171875 | 1394.9000244140625 | 1417.9000244140625 | 598869.0 | |
| 6 | [2024-05-30](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_30052024.csv) | MRF | 128000.0 | 128002.5 | 125050.0 | 125466.046875 | 8549.0 | |
| 7 | [2025-08-19](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_19082025.csv) | NAVA | 579.5 | 596.1500244140625 | 576.0 | 592.0999755859375 | 410356.0 | |
| 8 | [2023-12-12](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_12122023.csv) | USHAMART | 309.0 | 311.8500061035156 | 283.0 | 288.8500061035156 | 1631602.0 | |
| 9 | [2022-09-23](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_23092022.csv) | ASTERDM | 250.89999389648438 | 253.0 | 237.0 | 239.3000030517578 | 642063.0 | |
| 10 | [2024-07-09](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_09072024.csv) | SHYAMMETL | 712.9500122070312 | 721.0 | 700.9000244140625 | 701.8499755859375 | 799976.0 | |
| 11 | [2024-08-20](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_20082024.csv) | TECHM | 800.5 | 816.8250122070312 | 797.625 | 814.2999877929688 | 4884562.0 | |
| 12 | [2024-07-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08072024.csv) | AVANTIFEED | 614.7999877929688 | 615.0 | 597.0999755859375 | 601.0999755859375 | 339921.0 | |
| 13 | [2022-11-25](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25112022.csv) | TTML | 99.94999694824219 | 102.0999984741211 | 98.19999694824219 | 100.30000305175781 | 1034071.0 | |
| 14 | [2025-09-03](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_03092025.csv) | NH | 1774.800048828125 | 1820.0 | 1757.0 | 1809.199951171875 | 284953.0 | |
| 15 | [2026-11-17](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_17112026.csv) | RKFORGE | 790.4000244140625 | 804.0 | 777.3499755859375 | 782.2000122070312 | 1029524.0 | |
| 16 | [2022-12-28](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_28122022.csv) | INOXWIND | 27.450000762939453 | 27.5625 | 26.75 | 26.9375 | 1385460.0 | |
| 17 | [2025-08-07](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_07082025.csv) | SBILIFE | 1835.0 | 1863.0999755859375 | 1835.0 | 1861.0999755859375 | 742694.0 | |
| 18 | [2023-09-05](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_05092023.csv) | KAJARIACER | 1469.0 | 1495.0 | 1465.0 | 1475.1500244140625 | 146101.0 | |
| 19 | [2022-01-25](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_25012022.csv) | THANGAMAYL | 655.0 | 672.5 | 654.25 | 669.4500122070312 | 9644.0 | |
| 20 | [2026-09-03](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_03092026.csv) | SBILIFE | 1724.9000244140625 | 1741.9000244140625 | 1708.9000244140625 | 1715.0 | 648581.0 | |

## Check the rest of the handoff

- [ ] Rebuild from the [data instructions](../data/README.md) in an isolated
  checkout with the original inputs and dates. Record any missing inputs.
  A live rolling download can cover a different window.
- [ ] Compare sessions against an independent exchange calendar, allowing
  for listing dates, holidays, special sessions and symbol changes.
- [ ] Review the [flags](../data/processed/flags.csv), including ATGL on
  2023-01-30 and ASTERDM on 2024-04-23. Record each disposition by date,
  ticker, check and action. The ATGL return rounds to −20.00% in the log.
  Check source precision before classifying the move.
- [ ] Verify one real split or bonus from this universe by hand. Record the
  source notice, ticker, ex-date, factor, raw OHLCV, expected and observed
  values. Divide earlier prices by the factor and multiply earlier volume
  by it. Check that the event was applied once.
- [ ] Record rows checked out of 20, unresolved issues and a dated decision
  in [VALIDATION.md](../VALIDATION.md#week-1-data). Leave any unchecked
  item open. Use a separate review for changes you authored.
