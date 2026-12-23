"""Offline tests with hand-written expected dates, values and failure reasons."""

from datetime import date
from decimal import Decimal
from itertools import permutations
from pathlib import Path

import pytest

from backtester.data_loader import load_prices


FIXTURES = Path(__file__).parent / "fixtures"
HEADER = "date,ticker,open,high,low,close,volume\n"


def test_three_sessions_preserve_precision_and_zero_volume() -> None:
    path = FIXTURES / "single_ticker.csv"
    original = path.read_bytes()
    bars = load_prices(path)
    assert path.read_bytes() == original
    assert [bar.date for bar in bars] == [
        date(2024, 2, 28),
        date(2024, 2, 29),
        date(2024, 3, 1),
    ]
    assert [bar.ticker for bar in bars] == ["AAA", "AAA", "AAA"]
    assert [bar.volume for bar in bars] == [100, 0, 250]
    assert all(isinstance(bar.volume, Decimal) for bar in bars)
    assert all(
        isinstance(price, Decimal)
        for bar in bars
        for price in (bar.open, bar.high, bar.low, bar.close)
    )
    assert str(bars[0].close) == "10.123456789012345678901234567890"
    assert bars[1].open == bars[1].high == Decimal("10.25")
    assert bars[1].close == bars[1].low == Decimal("10.00")
    assert bars[2].open == bars[2].low == Decimal("10.00")
    assert bars[2].close == bars[2].high == Decimal("11.25")


@pytest.mark.parametrize("text", ["866378.0", "0.00", "1.5", "250.12345678901234567890"])
def test_preserves_decimal_volume(tmp_path: Path, text: str) -> None:
    path = tmp_path / "volume.csv"
    path.write_text(HEADER + f"2024-02-29,AAA,10,12,9,11,{text}\n", encoding="utf-8")
    bar, = load_prices(path)
    assert isinstance(bar.volume, Decimal)
    assert str(bar.volume) == text


def test_all_permutations_match_expected_order_and_values(tmp_path: Path) -> None:
    path = FIXTURES / "two_tickers_unsorted.csv"
    bars = load_prices(path)
    assert [
        (b.date, b.ticker, b.open, b.high, b.low, b.close, b.volume) for b in bars
    ] == [
        (date(2024, 2, 29), "AAA", 11, 13, 10, 12, 310),
        (date(2024, 2, 29), "BBB", 21, 23, 20, 22, 410),
        (date(2024, 3, 1), "AAA", 12, 14, 11, 13, 320),
        (date(2024, 3, 1), "BBB", 22, 24, 21, 23, 420),
    ]
    shuffled = tmp_path / "shuffled.csv"
    for rows in permutations(path.read_text(encoding="utf-8").splitlines()[1:]):
        shuffled.write_text(HEADER + "\n".join(rows), encoding="utf-8")
        assert load_prices(shuffled) == bars


def test_missing_bar_stays_absent() -> None:
    bars = load_prices(FIXTURES / "missing_bar.csv")
    assert [(b.date, b.ticker) for b in bars] == [
        (date(2024, 2, 28), "AAA"),
        (date(2024, 2, 28), "BBB"),
        (date(2024, 2, 29), "AAA"),
        (date(2024, 3, 1), "AAA"),
        (date(2024, 3, 1), "BBB"),
    ]


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("impossible_date.csv", "row 2: invalid date '2024-02-30', expected YYYY-MM-DD"),
        ("invalid_high.csv", "row 2: close exceeds high"),
        ("negative_volume.csv", "row 2: volume must be nonnegative and finite"),
        ("blank_price.csv", "row 3: open is blank"),
        (
            "duplicate.csv",
            "row 4: duplicate date/ticker 2024-03-01 AAA (first seen at row 2)",
        ),
    ],
)
def test_malformed_fixtures(filename: str, expected: str) -> None:
    path = FIXTURES / filename
    original = path.read_bytes()
    with pytest.raises(ValueError) as error:
        load_prices(path)
    assert str(error.value) == expected
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "row, reason",
    [
        ("20240229,AAA,10,12,9,11,1", "invalid date"),
        ("2024-02-29,   ,10,12,9,11,1", "ticker is blank"),
        ("2024-02-29,AAA,0,12,9,11,1", "open must be positive and finite"),
        ("2024-02-29,AAA,10,Infinity,9,11,1", "high must be positive and finite"),
        ("2024-02-29,AAA,10,12,-9,11,1", "low must be positive and finite"),
        ("2024-02-29,AAA,10,12,9,NaN,1", "close must be positive and finite"),
        ("2024-02-29,AAA,10,12,9,abc,1", "close is not a decimal number"),
        ("2024-02-29,AAA,10,12,9,1__1,1", "close is not a decimal number"),
        ("2024-02-29,AAA,10,9,12,11,1", "low exceeds high"),
        ("2024-02-29,AAA,8,12,9,11,1", "open is below low"),
        ("2024-02-29,AAA,13,12,9,11,1", "open exceeds high"),
        ("2024-02-29,AAA,10,12,9,8,1", "close is below low"),
        ("2024-02-29,AAA,10,12,9,12.000000000000000001,1", "close exceeds high"),
        ("2024-02-29,AAA,10,12,9,11,-0.01", "volume must be nonnegative and finite"),
        ("2024-02-29,AAA,10,12,9,11,NaN", "volume must be nonnegative and finite"),
        ("2024-02-29,AAA,10,12,9,11,Infinity", "volume must be nonnegative and finite"),
        ("2024-02-29,AAA,10,12,9,11,abc", "volume is not a decimal number"),
        ("2024-02-29,AAA,10,12,9,11,", "volume is blank"),
        ("2024-02-29,AAA,10,12,9,11", "expected 7 columns, got 6"),
        ("2024-02-29,AAA,10,12,9,11,1,2", "expected 7 columns, got 8"),
    ],
)
def test_rejects_invalid_rows(tmp_path: Path, row: str, reason: str) -> None:
    path = tmp_path / "invalid.csv"
    path.write_text(HEADER + row, encoding="utf-8")
    with pytest.raises(ValueError) as error:
        load_prices(path)
    assert str(error.value).startswith(f"row 2: {reason}")


@pytest.mark.parametrize(
    "header",
    [
        "",
        "ticker,date,open,high,low,close,volume",
        "date,ticker,open,high,low,close,adj_close,volume",
    ],
)
def test_requires_exact_header(tmp_path: Path, header: str) -> None:
    path = tmp_path / "wrong_header.csv"
    path.write_text(header, encoding="utf-8")
    with pytest.raises(ValueError, match="^row 1: expected header"):
        load_prices(path)


def test_duplicate_after_trimming_ticker(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.csv"
    path.write_text(
        HEADER + "2024-02-29,AAA,10,12,9,11,1\n2024-02-29, AAA ,10,12,9,11,2",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="^row 3: duplicate date/ticker"):
        load_prices(path)


def test_unclosed_quote_reports_start_of_record(tmp_path: Path) -> None:
    path = tmp_path / "unclosed.csv"
    path.write_text(
        HEADER + '2024-02-29,AAA,10,12,9,11,1\n2024-03-01,"AAA,10,12,9,11,2\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="^row 3: unexpected end of data"):
        load_prices(path)


def test_encoding_error_reports_the_bad_row(tmp_path: Path) -> None:
    path = tmp_path / "encoding.csv"
    path.write_bytes(
        HEADER.encode("utf-8-sig")
        + b"2024-02-29,AAA,10,12,9,11,1\n2024-03-01,\xff,10,12,9,11,2\n"
    )
    with pytest.raises(ValueError, match="^row 3: .*utf-8"):
        load_prices(path)
