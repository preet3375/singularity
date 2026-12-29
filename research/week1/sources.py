"""Cache public NSE evidence for the 50-stock audit. Run explicitly, never on import."""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = HERE / "cache"
OLD = ROOT / "backtester/research/task06/work/nse"
PRICES = ROOT / "data/processed/prices.csv"
INDEX = "https://www.nseindia.com/api/historicalOR/indicesHistory?indexType=NIFTY%2050"
ACTIONS = "https://www.nseindia.com/api/corporates-corporateActions?"
EXTRA = ("2023-01-27 2023-01-30 2024-04-22 2024-04-23 2024-05-23 2024-05-24 "
         "2024-10-21 2024-10-22 2024-10-23 2024-10-24 2024-10-25 2026-12-17 2026-12-18 "
         "2025-01-31 2025-02-03 2025-02-04 2025-02-05 2025-02-06 2025-02-07 "
         "2025-02-10 2025-02-11 2025-02-12").split()


def sample():
    with PRICES.open(newline="", encoding="utf-8-sig") as f:
        keys = sorted((r["date"], r["ticker"]) for r in csv.DictReader(f))
    return random.Random(606).sample(keys, 20)


def report(day):
    return "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_" + date.fromisoformat(day).strftime("%d%m%Y.csv")


def jobs():
    with (PRICES.parent / "flags.csv").open(newline="") as f:
        dates = {r["date"] for r in csv.DictReader(f) if r["check"] == "not_a_weekday"}
    for day in sorted(dates.union(EXTRA, (d for d, _ in sample()))):
        yield day + ".csv", report(day)
    start = date(2021, 12, 15)
    while start <= date(2026, 12, 16):
        end = min(start + timedelta(days=89), date(2026, 12, 16))
        yield f"index_{start}.json", f"{INDEX}&from={start:%d-%m-%Y}&to={end:%d-%m-%Y}"
        start = end + timedelta(days=1)
    yield "index_2026-12-17.json", INDEX + "&from=17-12-2026&to=18-12-2026"
    yield "symbols.csv", "https://nsearchives.nseindia.com/content/equities/symbolchange.csv"
    yield "listings.csv", "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
    for year in range(2022, 2027):
        end = "18-12" if year == 2026 else "31-12"
        yield f"events_{year}.json", ACTIONS + urlencode(
            dict(index="equities", from_date=f"01-01-{year}", to_date=f"{end}-{year}")
        )


def source(name):
    if (CACHE / name).exists():
        return CACHE / name
    return OLD / name


def fetch():
    CACHE.mkdir(exist_ok=True)
    for name, url in jobs():
        if source(name).exists():
            continue
        try:
            request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
            with urlopen(request, timeout=18) as response:
                body = response.read()
            if name.endswith(".json"):
                data = json.loads(body)
                if not data:
                    raise ValueError("empty report")
                if name.startswith("events_") and any(
                    row["exDate"][-4:] != name[7:11] for row in data
                ):
                    raise ValueError("unexpected event year")
            elif b"SYMBOL" not in body[:150]:
                raise ValueError("unexpected CSV")
            (CACHE / name).write_bytes(body)
            print(name, len(body), flush=True)
        except (OSError, ValueError) as e:
            print(name, e, flush=True)
        sleep(0.6)


if __name__ == "__main__":
    fetch()
