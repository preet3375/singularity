# Singularity Data Pipeline (`data/`)

Historical and daily NSE OHLCV data collection, cleaning, corporate-action adjustment, validation, and export.

## Structure
- `raw/` — Untouched raw downloads (`nifty500_constituents.csv`, `stocks/`, `bhavcopy/`, `corporate_actions/`). Never edit by hand.
- `processed/` — Generated outputs (`singularity.db`, `prices.csv`, `flags.csv`, `universe_sectors.csv`).
- `tickers.txt` — Unbiased 50-stock universe sampled from NIFTY 500.
- `select_universe.py` — Automated stratified random sampler for NIFTY 500.
- `config.py` — Paths, date range, and request pacing.
- `download.py`, `parse.py`, `clean.py`, `adjust.py`, `validate.py`, `store.py` — Pipeline stages.
- `build_all.py` — One-time full historical build.
- `update.py` — Daily incremental update entry point.
- `tests/` — Unit tests and `sample_data/` fixtures.

## Universe Selection Methodology (Stratified Random Sampling)
To avoid selection bias (such as picking popular or historically high-performing stocks), the 50-stock universe is generated automatically by `data/select_universe.py`:

1. **Source:** Fetch the official NIFTY 500 constituent list with sector (`Industry`) classifications from `https://niftyindices.com/IndexConstituent/ind_nifty500list.csv` (saved untouched to `data/raw/nifty500_constituents.csv`).
2. **Group & Percentage:** Group all 500 companies by `Industry` and compute each sector's percentage share of the NIFTY 500.
3. **Proportional Allocation:** Allocate `N = 50` slots across sectors using exact proportional quotas and the largest-remainder method (ties broken deterministically by sector name).
4. **Reproducible Sampling:** Sort each sector deterministically by `(Industry, Symbol)` and sample without replacement using `numpy.random.default_rng(seed=42)`.
5. **No Manual Overrides:** No stocks were manually added, removed, or swapped after sampling.

- **Random Seed:** `42`
- **Target Universe Size:** `50`

### Sector Breakdown (`seed=42`)
| Sector | NIFTY 500 Count | NIFTY 500 % | Selected |
| :--- | ---: | ---: | ---: |
| Automobile and Auto Components | 40 | 8.0% | 4 |
| Capital Goods | 69 | 13.8% | 7 |
| Chemicals | 26 | 5.2% | 3 |
| Construction | 13 | 2.6% | 1 |
| Construction Materials | 11 | 2.2% | 1 |
| Consumer Durables | 16 | 3.2% | 2 |
| Consumer Services | 23 | 4.6% | 2 |
| Diversified | 1 | 0.2% | 0 |
| Fast Moving Consumer Goods | 28 | 5.6% | 3 |
| Financial Services | 98 | 19.6% | 10 |
| Healthcare | 44 | 8.8% | 4 |
| Information Technology | 25 | 5.0% | 3 |
| Media Entertainment & Publication | 4 | 0.8% | 0 |
| Metals & Mining | 20 | 4.0% | 2 |
| Oil Gas & Consumable Fuels | 19 | 3.8% | 2 |
| Power | 19 | 3.8% | 2 |
| Realty | 14 | 2.8% | 1 |
| Services | 14 | 2.8% | 1 |
| Telecommunication | 11 | 2.2% | 1 |
| Textiles | 5 | 1.0% | 1 |
| **Total** | **500** | **100.0%** | **50** |

### Final Selected 50 Tickers (`data/tickers.txt`)
`ANANDRATHI`, `ASTERDM`, `ASTRAL`, `ATGL`, `ATHERENERG`, `AVANTIFEED`, `BANDHANBNK`, `CARBORUNIV`, `CENTRALBK`, `CHAMBLFERT`, `ETERNAL`, `FACT`, `FIVESTAR`, `GAIL`, `GODREJCP`, `GODREJPROP`, `HEROMOTOCO`, `HEXT`, `ICICIBANK`, `INDIACEM`, `INDIGO`, `INFY`, `INOXWIND`, `IRCTC`, `J&KBANK`, `JPPOWER`, `JSL`, `JUBLINGREA`, `KAJARIACER`, `M&MFIN`, `MAZDOCK`, `MFSL`, `MRF`, `NATCOPHARM`, `NAVA`, `NBCC`, `NH`, `RKFORGE`, `RRKABEL`, `SARDAEN`, `SBILIFE`, `SHYAMMETL`, `TATACONSUM`, `TATAINVEST`, `TECHM`, `THANGAMAYL`, `TORNTPHARM`, `TRIDENT`, `TTML`, `USHAMART`

## How to Run
```bash
# 1. Reproduce the 50-stock universe (seed=42)
python -m data.select_universe

# 2. Full historical build (one-time)
python -m data.build_all

# 3. Daily incremental update
python -m data.update

# 4. Run tests
python -m pytest data/tests -v
```

## Data Format
Standardized `prices.csv` columns:
`date, ticker, open, high, low, close, adj_close, volume`

## Data Sources
- Universe & Sectors: Official Nifty Indices NIFTY 500 constituent CSV
- Price History & Daily Updates: `yfinance` (`.NS` symbols), with NSE bhavcopy/corporate-action support hooks in `adjust.py`
