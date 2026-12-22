# Findings for Member 1 · b87d796

**Recommendation: hold integration.** The offline rebuild reproduces the published files,
including the issues below. No pipeline, source CSV or shared configuration was changed.
This is a local log, not a sent message or a signed review.

## Open items

| ID | Evidence | Requested resolution |
| --- | --- | --- |
| 01 · Schema | The [strict loader](../../data_loader.py) fails on row 1. The export includes `adj_close` before `volume`. The data README also describes title-case headers. | Supply `date,ticker,open,high,low,close,volume` in that order. Keep decimal volume. Confirm on the actual delivered file. |
| 02 · Missing sessions | [Session exceptions](results/sessions.csv) show 390 missing keys. All 65 tickers traded on each of six absent dates. | Reconcile the six sessions against the linked EQ reports. Restore verified observations or document exclusions. Avoid forward filling. |
| 03 · Holiday | The 64 rows on 2026-01-15 have zero volume. [NSE CMTR72260](https://nsearchives.nseindia.com/content/circulars/CMTR72260.pdf) declares a holiday. The report requested for Jan 15 contains Jan 14 rows. | Quarantine the 64 rows. SIEMENS being absent on that day is not a missing session. Check the internal date before using any archive file. |
| 04 · Volume | [72 other zero-volume rows](results/volume_exceptions.csv) have positive NSE traded quantity. 64 are on 2025-03-18. The other dates are 2022-09-12, 2022-10-24, 2024-01-15 and 2025-09-08. | Reconcile with the vendor files and the relevant corporate actions before correcting volumes. Check the missing-volume-to-zero step in `clean.py`. Root cause is unconfirmed. |
| 05 · ITC | Sample #15 differs after a provisional normalization. See below. | Supply adjustment factors with effective dates, price precision, and volume rounding method. |
| 06 · Corporate actions | `build_all.py` calls `apply_split_adjustments(cleaned)` without an action table. Its current implementation returns a copy. The stored Yahoo data already reflect at least two bonuses. | Document which events are embedded, supply the event ledger, and prevent any second adjustment. Review VEDL before attributing the move to economic loss. |
| 07 · Provenance | README describes NSE as primary. `download.py` actually uses yfinance with `auto_adjust=False`. Only `flags.csv` was present as validation output. | Align documentation, attach the original run log, version lock, calendar and data-vintage record. |

### Sessions

The missing dates are [2023-11-12](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_12112023.csv),
[2024-01-20](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_20012024.csv),
[2024-03-02](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_02032024.csv),
[2024-05-18](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_18052024.csv),
[2026-02-01](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_01022026.csv)
and [2026-11-08](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_08112026.csv).
The reference has 1,242 dates. The reconciliation is 1,242 × 65 − 390 + 64 = 80,404.
A seven-calendar-day gap test alone misses these cases.

### ITC · 18 September 2024

The [NSE notice](https://nsearchives.nseindia.com/web/sites/default/files/2024-12/ind_prs30122024.pdf)
confirms the hotel demerger event on 6 January 2025. It does not specify the vendor's
back-adjustment algorithm. The 1-for-10 entitlement in a different company is not a share split.

A diagnostic scale from a **different date**, [3 January 2025](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_03012025.csv),
uses NSE close ₹481.60 divided by the export close rounded to ₹463.74.
At approximately 1.03851296, all four [sample prices](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_18092024.csv)
come within half a paise. Nearest-integer normalized volume is 5,638,730,
versus 5,638,729 exported. The anchor itself has a +1 share residual.
The [ex-date row](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_06012025.csv)
matches without scaling. The provisional factor depends on the export and cannot
serve as independent confirmation. Keep the row unresolved.

## Moves beyond 20%

[Both NSE closes for every move](results/moves.csv) agree within the local tolerance.
All seven dates and symbols match the supplied flags. These are observed price
changes. Economic attribution requires separate event evidence.

| Session | Symbol | NSE prior → current ₹ | Export change | Review |
| --- | --- | ---: | ---: | --- |
| 2023-02-01 | ADANIENT | 2973.90 → 2135.35 | −28.20% | Confirmed price pair |
| 2023-02-02 | ADANIENT | 2135.35 → 1565.25 | −26.70% | Confirmed price pair |
| 2023-02-08 | ADANIENT | 1802.95 → 2164.25 | +20.04% | Above strict threshold |
| 2024-06-04 | ADANIPORTS | 1583.95 → 1248.95 | −21.15% | Confirmed price pair |
| 2024-11-21 | ADANIENT | 2821.50 → 2183.65 | −22.61% | Confirmed price pair |
| 2025-03-11 | INDUSINDBK | 900.50 → 655.95 | −27.16% | Confirmed price pair |
| 2026-04-30 | VEDL | 773.60 → 271.55 | −64.90% | Corporate-action review required |

For VEDL check the [NSE special session](https://nsearchives.nseindia.com/content/circulars/CMTR73856.pdf)
and [issuer demerger disclosure](https://nsearchives.nseindia.com/corporate/VEDL_16052026123241_VEDLSEIntimationCostofApportionmentsigned.pdf).
The series alone does not value the additional securities. No adjustment or return override was applied.
