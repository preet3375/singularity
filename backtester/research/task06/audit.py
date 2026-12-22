"""Independent checks on the pinned CSVs. Reads cached evidence, never writes to data/."""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal as D

from fetch import SYMBOLS, jobs, report, windows
from source import BASE, NSE, ROOT, SEED, SRC, WORK, rows, sample

sys.path.insert(0, str(ROOT))
from backtester.data_loader import load_prices

FIELDS = ("open", "high", "low", "close", "volume")
HEADER = ("date", "ticker", *FIELDS)
REPORT_FIELDS = ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "TTL_TRD_QNTY")
SPECIAL = ("2023-11-12", "2024-01-20", "2024-03-02", "2024-05-18", "2026-02-01", "2026-11-08")
OUT = BASE / "results"
LIMIT = D("0.005")  # half a paise, a local comparison rule only


def save(path, records):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def read_report(day):
    with (NSE / (day + ".csv")).open(encoding="latin1", newline="") as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        result = {}
        for row in reader:
            if row["SERIES"].strip() != "EQ":
                continue
            ticker = row["SYMBOL"].strip()
            if row["DATE1"].upper() != date.fromisoformat(day).strftime("%d-%b-%Y").upper():
                raise ValueError(f"Wrong session in {day} report: {row['DATE1']}")
            if ticker in result:
                raise ValueError(f"Duplicate EQ listing {ticker} on {day}")
            result[ticker] = tuple(D(row[k]) for k in REPORT_FIELDS)
        return result


def values(row):
    return tuple(D(row[k]) for k in FIELDS)


def normalized(raw, factor):
    return (*(p / factor for p in raw[:4]), (raw[4] * factor).to_integral_value())


def compare(a, b):
    delta = tuple(x - y for x, y in zip(a, b, strict=True))
    return delta, max(map(abs, delta[:4])) <= LIMIT and delta[4] == 0


def compare_row(day, ticker, data):
    original = values(data[day, ticker])
    raw = read_report(day)[ticker]
    factor, basis = D(1), "Unadjusted EQ, no rescaling"
    if ticker == "PIDILITIND" and day < "2025-09-23":
        factor, basis = D(2), "1:1 bonus 2025-09-23 (NSE FAOP70276)"
    if ticker == "RELIANCE" and day < "2024-10-28":
        factor, basis = D(2), "1:1 bonus 2024-10-28 (NSE FAOP64621)"
    if ticker == "ITC" and day < "2025-01-06":
        # Cross-date diagnostic only. Never fit the factor to the sampled row.
        anchor = read_report("2025-01-03")["ITC"][3]
        factor = anchor / D(data["2025-01-03", "ITC"]["close"]).quantize(D(".01"))
        basis = "Provisional ITC history scale from Jan 3 closes. Vendor method pending"
    reference = normalized(raw, factor)
    delta, match = compare(original, reference)
    status = "within tolerance" if match else "unresolved"
    if "Provisional" in basis:
        status = "pending basis" if match else "unresolved"
    result = dict(date=day, ticker=ticker, status=status, basis=basis, factor=factor)
    for key, group in [("export", original), ("nse", raw), ("comparable", reference), ("delta", delta)]:
        result.update({f"{key}_{k}": n for k, n in zip(FIELDS, group, strict=True)})
    result["explanation"] = ("no numeric difference" if not any(delta) else
        "small decimal residual consistent with vendor precision" if match else "needs investigation")
    result["source"] = report(date.fromisoformat(day))
    return result


def calendar(data, universe, summary):
    sessions = set()
    for start, end, link in windows():
        index = json.loads((NSE / f"index_{start}.json").read_bytes())["data"]
        for row in index:
            day = datetime.strptime(row["EOD_TIMESTAMP"], "%d-%b-%Y").date()
            if row["EOD_INDEX_NAME"] != "NIFTY 50" or not start <= day <= end:
                raise ValueError(f"unexpected index record in {link}")
            sessions.add(str(day))
    summary["index_dates"] = len(sessions)
    summary["additional_equity_dates"] = sorted(set(SPECIAL) - sessions)
    sessions.update(SPECIAL)
    summary["reference_dates"] = len(sessions)
    export = defaultdict(set)
    for day, ticker in data:
        export[day].add(ticker)
    exceptions = []
    for day in sorted(sessions | export.keys()):
        if day not in sessions:
            unexpected = sorted(export[day])
            zero = sum(D(data[day, t]["volume"]) == 0 for t in unexpected)
            exceptions.append(dict(date=day, issue="non-session", count=len(unexpected),
                zero_volume=zero, tickers=" ".join(unexpected),
                evidence="https://nsearchives.nseindia.com/content/circulars/CMTR72260.pdf"))
        elif missing := universe - export[day]:
            listed = read_report(day)
            confirmed = sorted(missing & listed.keys())
            exceptions.append(dict(date=day, issue="absent despite EQ record", count=len(confirmed),
                zero_volume=sum(listed[t][-1] == 0 for t in confirmed), tickers=" ".join(confirmed),
                evidence=report(date.fromisoformat(day))))
            if set(confirmed) != missing:
                raise ValueError(f"check listings for {day}: {missing-set(confirmed)}")
    save(OUT / "sessions.csv", exceptions)
    summary["missing_session_pairs"] = sum(x["count"] for x in exceptions if x["issue"].startswith("absent"))
    summary["extra_pairs"] = sum(x["count"] for x in exceptions if x["issue"] == "non-session")
    with (NSE / "symbols.csv").open(encoding="latin1") as f:
        changes = list(csv.reader(f))[1:]
    dates = []
    hits = []
    for row in changes:
        company, old, new, when = [x.strip() for x in row]
        when = datetime.strptime(when, "%d-%b-%Y").date().isoformat()
        dates.append(when)
        if {old, new} & universe:
            hits.append(dict(date=when, old=old, new=new, company=company,
                             in_window=min(sessions) <= when <= max(sessions), source=SYMBOLS))
    save(OUT / "symbols.csv", hits)
    summary["latest_symbol_entry"] = max(dates)
    summary["in_window_changes"] = sum(r["in_window"] for r in hits)


def flags(data, summary):
    logged = {(r["date"], r["ticker"]): D(r["ret"]) for r in rows(SRC / "processed/flags.csv")}
    last = {}
    findings = []
    for (day, ticker), row in sorted(data.items()):
        price = D(row["close"])
        if ticker in last:
            prev_day, prev = last[ticker]
            if abs(price - prev) > D("0.20") * prev:
                move = price / prev - 1
                old = read_report(prev_day)[ticker][3]
                new = read_report(day)[ticker][3]
                findings.append(dict(date=day, ticker=ticker, previous_date=prev_day,
                    previous_close=prev, close=price, return_fraction=move,
                    logged_fraction=logged.get((day,ticker)), nse_previous=old, nse_close=new,
                    nse_fraction=new/old-1,
                    close_pair_matches=max(abs(prev-old),abs(price-new)) <= LIMIT,
                    previous_url=report(date.fromisoformat(prev_day)), url=report(date.fromisoformat(day))))
        last[ticker] = day, price
    save(OUT / "moves.csv", findings)
    summary["moves"] = len(findings)
    summary["flag_keys_identical"] = {(r["date"],r["ticker"]) for r in findings} == logged.keys()
    summary["flag_return_max_abs_delta"] = str(max(abs(r["return_fraction"]-r["logged_fraction"]) for r in findings))
    summary["flag_pair_matches"] = sum(r["close_pair_matches"] for r in findings)


def zeros(data, summary):
    by_day = defaultdict(list)
    for (day, ticker), row in data.items():
        if D(row["volume"]) == 0:
            by_day[day].append(ticker)
    findings = []
    for day, tickers in sorted(by_day.items()):
        if day == "2026-01-15":  # Holiday. The report URL returns the prior session.
            continue
        reference = read_report(day)
        for ticker in tickers:
            raw = reference[ticker]
            findings.append(dict(date=day, ticker=ticker, export_volume=0,
                nse_volume=raw[4], export_close=data[day,ticker]["close"],
                nse_unadjusted_close=raw[3], source=report(date.fromisoformat(day))))
    save(OUT / "volume_exceptions.csv", findings)
    summary["zero_despite_nse_trades"] = sum(r["nse_volume"] > 0 for r in findings)


def main():
    OUT.mkdir(exist_ok=True)
    path = SRC / "processed/prices.csv"
    prices = rows(path)
    data = {(r["date"],r["ticker"]):r for r in prices}
    universe = {k[1] for k in data}
    target = set((SRC / "tickers.txt").read_text().split())
    summary = dict(seed=SEED, rows=len(prices), tickers=len(universe),
                   dates=len({k[0] for k in data}), duplicates=len(prices)-len(data),
                   universe_difference=sorted(target ^ universe), invalid_ohlcv=0, zero_volume=0)
    for row in prices:
        o,h,l,c,v = values(row)
        if not (all(x.is_finite() for x in (o,h,l,c,v)) and
                0 < l <= min(o,c) <= max(o,c) <= h and v >= 0):
            summary["invalid_ohlcv"] += 1
        summary["zero_volume"] += v == 0
    try:
        summary["direct_loader"] = len(load_prices(path))
    except ValueError as error:
        summary["direct_loader"] = str(error)
    projected = WORK / "seven_columns.csv"
    save(projected, [{k:r[k] for k in HEADER} for r in prices])
    bars = load_prices(projected)
    summary["projected_rows"] = len(bars)
    summary["projected_differences"] = sum(
        values(data[str(b.date),b.ticker]) != (b.open,b.high,b.low,b.close,b.volume) for b in bars)
    calendar(data, universe, summary)
    flags(data, summary)
    zeros(data, summary)
    comparisons = [dict(number=i, **compare_row(day,ticker,data))
                   for i,(day,ticker) in enumerate(sample(prices), 1)]
    save(OUT / "comparisons.csv", comparisons)
    summary["sample"] = dict(Counter(r["status"] for r in comparisons))
    save(OUT / "actions.csv", [compare_row(day,t,data) for day,t in [
        ("2024-10-25","RELIANCE"), ("2024-10-28","RELIANCE"),
        ("2025-01-03","ITC"), ("2025-01-06","ITC")]])
    save(OUT / "sources.csv", [dict(file=name,sha256=hashlib.sha256((NSE/name).read_bytes()).hexdigest(),
                                    url=url) for name,url in jobs()])
    print(summary)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
