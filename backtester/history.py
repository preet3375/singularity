"""Decision-time snapshots of completed daily bars for the local prototype."""

from bisect import bisect_left
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from itertools import groupby
from typing import Literal

from .data_loader import PriceBar


Phase = Literal["open", "close"]


def _check_count(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("bar count must be a positive integer")


@dataclass(frozen=True, slots=True)
class HistoryView:
    """Sorted symbols and their bounded, immutable windows at one decision."""

    symbols: tuple[str, ...]
    _windows: tuple[tuple[PriceBar, ...], ...]

    def trailing(self, ticker: str, count: int) -> tuple[PriceBar, ...]:
        """Return at most count visible bars, oldest first. Unknown symbols give ()."""
        _check_count(count)
        index = bisect_left(self.symbols, ticker)
        if index == len(self.symbols) or self.symbols[index] != ticker:
            return ()
        return self._windows[index][-count:]


@dataclass(frozen=True, slots=True)
class DecisionContext:
    """The only input needed by an observation callback."""

    clock: date
    phase: Phase
    history: HistoryView

    @property
    def eligible_symbols(self) -> tuple[str, ...]:
        return self.history.symbols


def decision_contexts(
    bars: Iterable[PriceBar], *, lookback: int, phase: Phase = "close"
) -> Iterator[DecisionContext]:
    """Yield one snapshot per observed date from date-ordered loader output.

    Open sees only previous closes. Close sees the whole session together.
    The lookback counts actual observations per symbol, including across gaps.
    """
    _check_count(lookback)
    if phase not in ("open", "close"):
        raise ValueError("phase must be 'open' or 'close'")

    windows: dict[str, tuple[PriceBar, ...]] = {}
    view = HistoryView((), ())
    previous: date | None = None
    for day, session in groupby(bars, key=lambda bar: bar.date):
        if previous is not None and day < previous:
            raise ValueError("bars must be in date order")
        previous = day

        if phase == "open":
            yield DecisionContext(day, phase, view)

        for bar in session:
            prior = windows.get(bar.ticker, ())
            if prior and prior[-1].date == day:
                raise ValueError(f"duplicate date/ticker {day} {bar.ticker}")
            # Replace only this ticker's window. Saved views keep their old tuples.
            windows[bar.ticker] = (prior + (bar,))[-lookback:]
        symbols = view.symbols
        if len(symbols) != len(windows):
            symbols = tuple(sorted(windows))
        view = HistoryView(symbols, tuple(windows[symbol] for symbol in symbols))

        if phase == "close":
            yield DecisionContext(day, phase, view)
