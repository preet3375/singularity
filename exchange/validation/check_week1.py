"""Member 3 cross-checks. Run explicitly with pytest from the repository root."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from math import log

import pytest

from backtester.guide01.run import HERE, OWN, PRACTICE, replay
from backtester.data_loader import PriceBar
from backtester.engine import run_backtest
from backtester.history import decision_contexts
from backtester.valuation import MissingValuationError


def test_practice(tmp_path):
    rows = (HERE / "practice/lab_prices.csv").read_text().splitlines()
    expected = (HERE / "practice/expected.txt").read_text().splitlines()
    path = tmp_path / "copy.csv"

    def run(data, rate="0.001", capital=1000):
        path.write_text("\n".join(data))
        return replay(path, replace(PRACTICE, cash=D(capital)), D(rate))

    assert len(expected) == 5 and run(rows) == expected
    assert expected[-1].split()[5] == "1038.94"
    free = run(rows, "0")
    assert free[-1].split()[5] == "1040.00" and all(r.split()[3] == "0.00" for r in free)
    flat = run(rows[:1] + [r[:10]+",100,100" for r in rows[1:]])
    assert flat[-1].split()[5:] == ["999.00", "0.00", "0.00"]
    changed = run(rows[:-1] + [rows[-1].replace(",110,", ",90,")])
    assert changed[:4] == expected[:4] and changed[-1].split()[5] == "939.04"
    with pytest.raises(ValueError, match="Bad price on 2026-01-07"):
        run(rows[:3] + [rows[3].rsplit(",", 1)[0]+",0"] + rows[4:])
    for data in (rows[:3]+rows[2:], rows[:3]+rows[2:3]+rows[4:], rows[:1]+rows[:0:-1]):
        with pytest.raises(ValueError, match="unique and oldest first"):
            run(data)
    for data in (rows[:-1], rows+["2026-01-12,10,11"]):
        with pytest.raises(ValueError, match="exactly five"):
            run(data)
    with pytest.raises(ValueError, match="insufficient cash"):
        run(rows, capital=510)


@pytest.mark.parametrize("folder,rule,start,plan", [
    (HERE, OWN, 10000, [6, 0, 0, -6, 0]),
    (HERE / "practice", PRACTICE, 1000, [0, 5, 0, 0, -5]),
])
def test_independent_ledger(folder, rule, start, plan):
    path = folder / "lab_prices.csv"
    output = replay(path, rule)
    assert output == (folder / "actual.txt").read_text().splitlines()
    cash, held, prior = D(start), 0, None
    for row, size, actual in zip(path.read_text().splitlines()[1:], plan, output, strict=True):
        day, opening, close = row.split(",")
        close = D(close)
        gross = size * D(opening)
        fee = abs(gross) / 1000
        held += size
        cash -= gross + fee
        ret = "NA NA" if prior is None else (
            f"{100*(close-prior)/prior:.2f} {100*log(close/prior):.2f}")
        assert actual == f"{day} {size} {held} {fee:.2f} {cash:.2f} {cash+held*close:.2f} {ret}"
        prior = close
    assert cash == (D("9899.4115") if folder == HERE else D("1038.94"))


def test_engine():
    def bar(i, price):
        return PriceBar(date(2025, 1, i), "Q", D(price), D(200), D(1), D(price), D(999))

    def run(bars):
        def decide(ctx):
            assert all(b.date <= ctx.clock for b in ctx.history.trailing("Q", 3))
            return {2: {"Q": .57}, 3: {}}.get(ctx.clock.day)
        return run_backtest(bars, lambda: decide, starting_cash=D(1000), lookback=3,
                            slippage_bps=25, fee_bps=10)

    bars = [bar(2, 101), bar(3, 104), bar(6, 120)]
    opens = list(decision_contexts(bars, lookback=3, phase="open"))
    assert [[b.close for b in ctx.history.trailing("Q", 3)] for ctx in opens] == [
        [], [101], [101, 104]]
    result = run(bars)
    assert result.sessions[:2] == run(bars[:2]+[bar(6, 45)]).sessions[:2]
    assert not result.sessions[0].opening_results
    assert [(f.quantity, f.price, f.fee) for f in result.fills] == [
        (5, D("104.26"), D(".5213")), (5, D("119.70"), D(".5985"))]
    assert result.daily[-1].cash == result.daily[-1].equity == D("1076.0802")
    missing = run([bars[0], replace(bars[1], ticker="R"), bars[2]])
    assert len(missing.rejections) == 1 and not missing.fills
    with pytest.raises(MissingValuationError):
        run(bars[:2] + [replace(bars[2], ticker="R")])


def test_pipeline(tmp_path):
    from data.clean import clean_prices
    from data.parse import parse_bhavcopy_csv
    from data.reconcile import reconcile_with_bhavcopy
    from data.store import (apply_corporate_action_to_db, export_prices_csv,
                            init_db, load_prices, upsert_prices)
    from data.update import _seed_db_from_csv_if_needed

    report = tmp_path / "report.csv"
    report.write_text("date,SYMBOL,ISIN,SERIES,open,high,low,close,volume\n"
                      "2024-03-01,ZOMATO,INE758T01015,EQ,100,101,98,99,600\n"
                      "2024-03-01,ZOMATO,INE758T01015,BL,100,101,98,99,900\n")
    bars = parse_bhavcopy_csv(report, ["ETERNAL"])
    assert bars.volume.tolist() == [600]
    for bad in ({"high": 98}, {"volume": -2}, {"open": float("inf")}, {"low": 0}):
        assert clean_prices(bars.assign(**bad)).empty
    fixed, stats = reconcile_with_bhavcopy(bars.assign(volume=0), ["ETERNAL"],
                                           bhavcopy_fetcher=lambda *_: bars)
    assert fixed.volume.tolist() == [600] and stats["fixed_zero_volume"] == 1
    db, new, csv = (tmp_path / n for n in ("a.db", "b.db", "prices.csv"))
    init_db(db)
    upsert_prices(fixed, db)
    event = ("ETERNAL", "2024-03-04", 2)
    assert apply_corporate_action_to_db(*event, db)
    export_prices_csv(db, csv)
    init_db(new)
    _seed_db_from_csv_if_needed(new, csv)
    assert not apply_corporate_action_to_db(*event, new)
    assert load_prices(new)[["open", "volume"]].values.tolist() == [[50, 1200]]
    with pytest.raises(ValueError, match="Conflicting"):
        apply_corporate_action_to_db(*event[:2], 3, new)
