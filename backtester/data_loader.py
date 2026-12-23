"""Read seven-column price CSVs without adjusting prices or filling gaps."""

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO


_HEADER = ["date", "ticker", "open", "high", "low", "close", "volume"]


@dataclass(frozen=True, slots=True)
class PriceBar:
    date: date
    ticker: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


def _decimal(field: str, text: str) -> Decimal:
    if not text:
        raise ValueError(f"{field} is blank")
    # Decimal accepts underscores even inside malformed numbers such as '1__2'.
    try:
        if "_" in text:
            raise InvalidOperation
        return Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{field} is not a decimal number") from None


def _price(field: str, text: str) -> Decimal:
    value = _decimal(field, text)
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{field} must be positive and finite")
    return value


def _parse_bar(row: list[str]) -> PriceBar:
    if len(row) != len(_HEADER):
        raise ValueError(f"expected 7 columns, got {len(row)}")
    day, ticker, open_text, high_text, low_text, close_text, volume_text = (
        cell.strip() for cell in row
    )
    try:
        session = date.fromisoformat(day)
        if session.isoformat() != day:  # Exclude compact dates and ISO week dates.
            raise ValueError
    except ValueError:
        raise ValueError(f"invalid date {day!r}, expected YYYY-MM-DD") from None
    if not ticker:
        raise ValueError("ticker is blank")

    opening = _price("open", open_text)
    high = _price("high", high_text)
    low = _price("low", low_text)
    close = _price("close", close_text)
    if low > high:
        raise ValueError("low exceeds high")
    for field, value in (("open", opening), ("close", close)):
        if value < low:
            raise ValueError(f"{field} is below low")
        if value > high:
            raise ValueError(f"{field} exceeds high")
    volume = _decimal("volume", volume_text)
    if not volume.is_finite() or volume < 0:
        raise ValueError("volume must be nonnegative and finite")
    return PriceBar(session, ticker, opening, high, low, close, volume)


def _decoded_lines(source: BinaryIO) -> Iterator[str]:
    # Decode one line at a time so a later encoding error cannot mask an earlier row.
    for number, line in enumerate(source, start=1):
        yield line.decode("utf-8-sig" if number == 1 else "utf-8")


def load_prices(path: str | Path) -> list[PriceBar]:
    """Return observed bars sorted by date and ticker, or fail at the first bad row.

    Row numbers refer to the source CSV before sorting, with the header at row 1.
    """
    bars: list[PriceBar] = []
    first_rows: dict[tuple[date, str], int] = {}
    with Path(path).open("rb") as source:
        reader = csv.reader(_decoded_lines(source), strict=True)
        row_number = 1
        try:
            if next(reader, None) != _HEADER:
                raise ValueError(f"expected header {','.join(_HEADER)}")
            while True:
                row_number = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                bar = _parse_bar(row)
                key = (bar.date, bar.ticker)
                if key in first_rows:
                    raise ValueError(
                        f"duplicate date/ticker {bar.date} {bar.ticker} "
                        f"(first seen at row {first_rows[key]})"
                    )
                first_rows[key] = row_number
                bars.append(bar)
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"row {row_number}: {exc}") from exc

    bars.sort(key=lambda bar: (bar.date, bar.ticker))
    return bars
