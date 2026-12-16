from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import yfinance as yf

TICKERS = """
RELIANCE TCS HDFCBANK INFY ICICIBANK HINDUNILVR ITC SBIN BHARTIARTL KOTAKBANK
LT AXISBANK ASIANPAINT MARUTI SUNPHARMA TITAN ULTRACEMCO BAJFINANCE NESTLEIND
WIPRO HCLTECH ONGC NTPC POWERGRID TATASTEEL M&M JSWSTEEL TECHM ADANIPORTS
ADANIENT COALINDIA BAJAJFINSV DRREDDY CIPLA GRASIM BRITANNIA EICHERMOT
HEROMOTOCO HINDALCO INDUSINDBK DIVISLAB APOLLOHOSP BPCL TATACONSUM SBILIFE
HDFCLIFE BAJAJ-AUTO UPL SHREECEM PIDILITIND DABUR GODREJCP HAVELLS SIEMENS
AMBUJACEM BANKBARODA PNB IOC GAIL VEDL DLF MUTHOOTFIN COLPAL MARICO BERGEPAINT
""".split()

END = date.today() + timedelta(days=1)
START = date.today() - timedelta(days=365 * 5 + 2)

RAW = Path("data/raw/stocks")
OUT = Path("data/processed")
RAW.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

print(f"Downloading {len(TICKERS)} tickers, {START} to {END} ...")
data = yf.download([f"{t}.NS" for t in TICKERS], start=START, end=END,
                   group_by="ticker", auto_adjust=False,
                   progress=False, threads=True)

frames, failed = [], []
for t in TICKERS:
    try:
        df = data[f"{t}.NS"].dropna(subset=["Close"])
        if len(df) < 1000:
            raise ValueError(f"only {len(df)} rows")
        df.to_csv(RAW / f"{t}.csv")                      # raw copy
        df = df.reset_index().rename(columns={
            "Date": "date", "Open": "open", "High": "high", "Low": "low",
            "Close": "close", "Adj Close": "adj_close", "Volume": "volume"})
        df["ticker"] = t
        frames.append(df[["date", "ticker", "open", "high", "low",
                          "close", "adj_close", "volume"]])
    except Exception as e:
        failed.append((t, str(e)))

prices = pd.concat(frames, ignore_index=True)
prices["date"] = pd.to_datetime(prices["date"]).dt.strftime("%Y-%m-%d")
prices = prices.drop_duplicates(["date", "ticker"]).sort_values(["date", "ticker"])
prices.to_csv(OUT / "prices.csv", index=False)

# quick validation: flag daily moves above 20%
p = prices.sort_values(["ticker", "date"]).copy()
p["ret"] = p.groupby("ticker")["close"].pct_change()
flags = p[p["ret"].abs() > 0.20]
flags.to_csv(OUT / "flags.csv", index=False)

print("Stocks      :", prices["ticker"].nunique())
print("Total rows  :", len(prices))
print("Date range  :", prices["date"].min(), "to", prices["date"].max())
print("Null values :", int(prices.isna().sum().sum()))
print("Flagged >20%:", len(flags), "(see data/processed/flags.csv)")
print("Failed      :", failed)
