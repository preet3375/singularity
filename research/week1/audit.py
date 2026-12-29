"""Offline Week 1 review. The sample, reference prices and calendar are independent of data/ code."""
import csv
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from math import prod
import re

from sources import ROOT, PRICES, jobs, report, sample, source

OUT = ROOT / "research/results/week1"
START, END = "2021-12-20", "2026-12-18"
FIELDS = ("open", "high", "low", "close", "volume")
NSE = ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "TTL_TRD_QNTY")
TOL = D("0.005")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, skipinitialspace=True))


def save(name, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def iso(text):
    return datetime.strptime(text, "%d-%b-%Y").date().isoformat()


def events(symbols, urls):
    result = []
    for name, url in urls.items():
        if not name.startswith("events_"):
            continue
        for item in json.loads(source(name).read_bytes()):
            ticker, purpose = item["symbol"], item["subject"]
            if ticker not in symbols or item["series"] != "EQ":
                continue
            if "Bonus" in purpose:
                a, b = map(int, re.search(r"(\d+)\s*:\s*(\d+)", purpose).groups())
                num, den = a + b, b
            elif "Split" in purpose:
                num, den = map(int, re.findall(r"\d+", purpose))
            else:
                continue
            result.append(dict(date=iso(item["exDate"]), ticker=ticker,
                               numerator=num, denominator=den, purpose=purpose, source=url))
    return sorted(result, key=lambda x: (x["date"], x["ticker"]))


def reference(day):
    rows = {}
    for r in read(source(day + ".csv")):
        if r["SERIES"] not in ("EQ", "BE", "BZ"):
            continue
        if iso(r["DATE1"]) != day:
            raise ValueError(f"Wrong session inside {day} report")
        symbol = r["SYMBOL"]
        if symbol not in rows or r["SERIES"] == "EQ":
            rows[symbol] = r
    return rows


def compare(day, ticker, row, reports, actions, changes):
    symbol = ticker
    for new, old, effective in changes:
        if symbol == new and day < effective:
            symbol = old
    if day not in reports:
        reports[day] = reference(day)
    raw = reports[day][symbol]
    factor = prod((D(e["numerator"]) / e["denominator"] for e in actions
                   if e["ticker"] == ticker and day < e["date"] <= END), start=D(1))
    values = [D(raw[col]) for col in NSE]
    expected = [v / factor for v in values[:4]] + [values[4] * factor]
    delta = [D(row[c]) - v for c, v in zip(FIELDS, expected)]
    match = all(abs(x) <= TOL for x in delta[:4]) and delta[4] == 0
    result = dict(date=day, ticker=ticker, symbol=symbol, series=raw["SERIES"],
                  factor=factor, numeric="match" if match else "review")
    for prefix, group in (("nse", values), ("export", [row[c] for c in FIELDS]), ("delta", delta)):
        result.update({prefix + "_" + c: v for c, v in zip(FIELDS, group)})
    return dict(**result, source=report(day))


def rights_window(check, sessions):
    # Diagnostic only. The team's declared split/bonus basis excludes rights.
    rows = [check(d, "THANGAMAYL") for d in sorted(sessions)
            if "2025-01-31" <= d <= "2025-02-12"]
    before = next(r["nse_close"] for r in rows if r["date"] == "2025-02-10")
    factor = before * 17 / (before * 15 + 2 * 1400)
    for r in rows:
        r["rights_divisor"] = factor
        r["fits_rights_scale"] = all(
            abs(D(r["export_" + c]) - r["nse_" + c] / factor) <= TOL for c in FIELDS[:4]
        ) and D(r["export_volume"]) == int(r["nse_volume"] * factor)
    save("rights.csv", rows)
    return {r["date"] for r in rows if r["fits_rights_scale"]}


def audit():
    OUT.mkdir(parents=True, exist_ok=True)
    urls = dict(jobs())
    save("sources.csv", [dict(name=n, url=u, sha256=hashlib.sha256(source(n).read_bytes()).hexdigest())
                         for n, u in urls.items()])
    rows = read(PRICES)
    symbols = set((ROOT / "data/tickers.txt").read_text().split())
    prices = {(r["date"], r["ticker"]): r for r in rows}
    if len(prices) != len(rows) or len(prices) != 59762 or len(symbols) != 50:
        raise ValueError("Unexpected snapshot or duplicate keys")
    actions = events(symbols, urls)
    save("actions.csv", actions)
    changes = [(r["NEW SYMBOL"], r["OLD SYMBOL"], iso(r["EFFECTIVE DATE"]))
               for r in read(source("symbols.csv")) if r["NEW SYMBOL"] in symbols
               and START <= iso(r["EFFECTIVE DATE"]) <= END]
    sessions = {iso(r["EOD_TIMESTAMP"]) for n in urls if n.startswith("index_")
                for r in json.loads(source(n).read_bytes())["data"]
                if r["EOD_INDEX_NAME"] == "NIFTY 50" and START <= iso(r["EOD_TIMESTAMP"]) <= END}
    # The index history omits this special Saturday. Require its actual NSE stock report.
    if not reference("2024-03-02"):
        raise ValueError("No special session evidence")
    sessions.add("2024-03-02")
    listings = {r["SYMBOL"]: iso(r["DATE OF LISTING"]) for r in read(source("listings.csv"))
                if r["SYMBOL"] in symbols}
    coverage = []
    for symbol in sorted(symbols):
        expected = {day for day in sessions if day >= listings[symbol]}
        actual = {day for day, t in prices if t == symbol}
        coverage.append(dict(ticker=symbol, listed=listings[symbol], first=min(actual),
                             last=max(actual), observed=len(actual), expected=len(expected),
                             missing=" ".join(sorted(expected - actual)), extra=" ".join(sorted(actual - expected))))
    save("coverage.csv", coverage)
    reports = {}

    def check(day, ticker):
        return compare(day, ticker, prices[day, ticker], reports, actions, changes)

    draw = [check(*key) for key in sample()]
    save("sample.csv", draw)
    extra = [check(d, t) for t, days in [
        ("INOXWIND", ["2024-05-23", "2024-05-24"]),
        ("ATGL", ["2023-01-27", "2023-01-30"]),
        ("ASTERDM", ["2024-04-22", "2024-04-23"]),
        ("ICICIBANK", [f"2024-10-{n}" for n in range(21, 26)]),
    ] for d in days]
    save("spot_checks.csv", extra)
    rights = rights_window(check, sessions)
    flags = read(PRICES.parent / "flags.csv")
    weekend = []
    for flag in flags:
        day, t, kind = (flag[c] for c in ("date", "ticker", "check"))
        if kind == "not_a_weekday":
            row = check(day, t)
            weekend.append(row)
            action = f"Keep special session. NSE {row['series']}, OHLCV {row['numeric']}."
            if row["series"] != "EQ":
                action += " Review series eligibility."
            if row["numeric"] != "match":
                action = "Hold. Review rights-adjusted OHLCV and inconsistent time window in rights.csv."
            link = row["source"]
        elif kind == "missing_trading_days" and day == "2022-04-18":
            if any("2022-04-13" < s < day for s in sessions):
                raise ValueError("Unexpected trading gap")
            action = "Keep. No intervening NIFTY 50 session after 13 April."
            link = urls["index_2022-03-15.json"]
        elif (day, t, kind) == ("2023-01-30", "ATGL", "move_beyond_20pct"):
            action = "Keep. NSE close return exactly -20%. Vendor precision crosses threshold."
            link = report(day)
        elif (day, t, kind) == ("2024-04-23", "ASTERDM", "move_beyond_20pct"):
            action = "Keep price return. INR 118 special dividend. Exclude from split factors."
            link = urls["events_2024.json"]
        else:
            raise ValueError(f"Unclassified flag {flag}")
        flag.update(action=action, source=link)
    save("flags.csv", flags)
    print("sessions", len(sessions), "events", len(actions), "flags", len(flags))
    for label, group in [("sample", draw), ("additional", extra), ("weekend", weekend)]:
        print(label, len(group), "matches", sum(r["numeric"] == "match" for r in group),
              "non-EQ", sum(r["series"] != "EQ" for r in group))
    if any(r["missing"] or r["extra"] for r in coverage):
        raise ValueError("Session discrepancy. See coverage.csv")
    issues = {(r["date"], r["ticker"]) for r in draw + extra + weekend if r["numeric"] != "match"}
    if issues != {("2025-02-01", "THANGAMAYL")} or rights != {
        "2025-02-01", "2025-02-03", "2025-02-04", "2025-02-05",
        "2025-02-06", "2025-02-07", "2025-02-10",
    }:
        raise ValueError("Findings changed. Recheck the data review.")
    print("HOLD: THANGAMAYL rights window", sorted(rights), "and non-EQ series")
    return actions


if __name__ == "__main__":
    audit()
