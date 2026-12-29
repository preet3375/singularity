"""Week 1 lab acceptance checks. Input mutations are made only on temporary copies."""
from decimal import Decimal
import subprocess
import sys

import pytest

from backtester.guide01.run import HERE, OWN, PRACTICE, Rule, replay

PRACTICE_FILE = HERE / "practice/lab_prices.csv"
ORIGINAL = PRACTICE_FILE.read_text().splitlines()
EXPECTED = (HERE / "practice/expected.txt").read_text().splitlines()


def copy_prices(tmp_path, lines):
    copy = tmp_path / "lab_prices.csv"
    copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return copy


def test_practice_matches_all_columns():
    assert replay(PRACTICE_FILE, PRACTICE) == EXPECTED
    assert (HERE / "practice/actual.txt").read_text().splitlines() == EXPECTED


def test_a_fee_disabled():
    rows = replay(PRACTICE_FILE, PRACTICE, Decimal("0"))
    assert all(line.split()[3] == "0.00" for line in rows)
    assert rows[-1].split()[5] == "1040.00"


def test_b_flat_prices(tmp_path):
    flat = [ORIGINAL[0]] + [row[:10] + ",100,100" for row in ORIGINAL[1:]]
    rows = replay(copy_prices(tmp_path, flat), PRACTICE)
    assert rows[-1].split()[5:] == ["999.00", "0.00", "0.00"]


def test_c_last_open_does_not_change_past(tmp_path):
    lines = ORIGINAL[:-1] + ["2026-01-09,90,108.90"]
    rows = replay(copy_prices(tmp_path, lines), PRACTICE)
    assert rows[:4] == EXPECTED[:4]
    assert rows[-1].split()[5] == "939.04"


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "Infinity", "", "1_000", "₹1"])
def test_d_bad_price(tmp_path, price):
    lines = ORIGINAL.copy()
    lines[3] = f"2026-01-07,109,{price}"
    with pytest.raises(ValueError, match="Bad price on 2026-01-07"):
        replay(copy_prices(tmp_path, lines), PRACTICE)


@pytest.mark.parametrize("lines,reason", [
    (ORIGINAL[:3] + ORIGINAL[2:], "unique and oldest first"),
    (ORIGINAL[:3] + [ORIGINAL[2]] + ORIGINAL[4:], "unique and oldest first"),
    (ORIGINAL[:1] + ORIGINAL[:0:-1], "unique and oldest first"),
    (ORIGINAL[:-1], "exactly five"),
    (ORIGINAL + ["2026-01-12,110,110"], "exactly five"),
    (["date,close,open"] + ORIGINAL[1:], "Expected date,open,close"),
    (ORIGINAL[:-1] + ["2026-02-30,1,1"], "day"),
])
def test_e_reject_bad_calendar_or_schema(tmp_path, lines, reason):
    with pytest.raises(ValueError, match=reason):
        replay(copy_prices(tmp_path, lines), PRACTICE)


def test_buy_must_also_cover_fee():
    with pytest.raises(ValueError, match="insufficient cash"):
        replay(PRACTICE_FILE, Rule("LAB", Decimal("510"), 2, 5, 5))


def test_own_cli_and_independent_balance(tmp_path):
    path = tmp_path / "actual.txt"
    result = subprocess.run(
        [sys.executable, "-B", "-m", "backtester.guide01.run", "--output", str(path)],
        cwd=HERE.parents[1], capture_output=True, text=True, check=True,
    )
    assert result.stdout == path.read_text() == (HERE / "actual.txt").read_text()
    rows = result.stdout.splitlines()
    assert len(rows) == 5
    assert [int(row.split()[1]) for row in rows] == [6, 0, 0, -6, 0]
    assert rows[-1].split()[2:6] == ["0", "0.00", "9899.41", "9899.41"]
    assert rows == replay(HERE / "lab_prices.csv", OWN)
