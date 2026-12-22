"""Read public official reports for the fixed review. Never transmit repo contents."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import time
from urllib.request import Request, urlopen

from source import NSE, SRC, rows, sample

ARCHIVE = "https://nsearchives.nseindia.com/"
SYMBOLS = ARCHIVE + "content/equities/symbolchange.csv"
INDEX = "https://www.nseindia.com/api/historicalOR/indicesHistory?indexType=NIFTY%2050"


def report(day):
    return ARCHIVE + "products/content/sec_bhavdata_full_" + day.strftime("%d%m%Y") + ".csv"


def windows():
    start, stop = date(2021, 12, 15), date(2026, 12, 16)
    while start <= stop:
        end = min(stop, start + timedelta(days=89))
        yield start, end, f"{INDEX}&from={start:%d-%m-%Y}&to={end:%d-%m-%Y}"
        start = end + timedelta(days=1)


def get(job):
    name, url = job
    path = NSE / name
    if path.exists():
        return
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36", "Accept": "*/*"})
        with urlopen(req, timeout=24) as response:
            data = response.read()
        if name.endswith(".json"):
            result = json.loads(data)["data"]
            if not result or not result[0].get("EOD_TIMESTAMP"):
                raise ValueError("no session records")
            print(name, len(result), result[0]["EOD_TIMESTAMP"], result[-1]["EOD_TIMESTAMP"], flush=True)
        elif b"SYMBOL" not in data[:150]:
            raise ValueError("invalid CSV")
        path.write_bytes(data)
    except Exception as exc:
        print(name, str(exc), flush=True)
    time.sleep(0.7)


def jobs():
    yield "symbols.csv", SYMBOLS
    prices = rows(SRC / "processed/prices.csv")
    dates = sorted({row["date"] for row in prices})
    needed = {day for day, ticker in sample(prices)}
    needed.update(r["date"] for r in prices if float(r["volume"]) == 0)
    needed.update(("2024-10-25", "2024-10-28", "2026-01-15", "2026-02-01",
                   "2026-11-08", "2025-01-03", "2025-01-06",
                   "2024-01-20", "2024-03-02", "2024-05-18", "2023-11-12"))
    for row in rows(SRC / "processed/flags.csv"):
        i = dates.index(row["date"])
        needed.update(dates[i-1:i+1])
    for day in sorted(needed):
        yield day + ".csv", report(date.fromisoformat(day))
    for start, end, url in windows():
        yield f"index_{start}.json", url


if __name__ == "__main__":
    NSE.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(get, jobs()))
