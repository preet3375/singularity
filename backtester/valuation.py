"""End-of-session valuation of simulated holdings in Decimal rupees."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, Inexact, localcontext

from .history import DecisionContext
from .portfolio import Portfolio, _MONEY, _validate_money


class MissingValuationError(ValueError):
    """A held symbol has no usable close for the valuation date."""


@dataclass(frozen=True, slots=True)
class PositionValue:
    ticker: str
    quantity: int
    mark_date: date
    mark: Decimal
    market_value: Decimal


@dataclass(frozen=True, slots=True)
class DailySnapshot:
    date: date
    starting_cash: Decimal
    cash: Decimal
    positions: tuple[PositionValue, ...]
    market_value: Decimal
    equity: Decimal
    cumulative_pnl: Decimal
    daily_return: Decimal | None

    @property
    def stale_symbols(self) -> tuple[str, ...]:
        return tuple(p.ticker for p in self.positions if p.mark_date < self.date)


def value_portfolio(
    portfolio: Portfolio,
    context: DecisionContext,
    *,
    previous: DailySnapshot | None = None,
    allow_stale: bool = False,
) -> DailySnapshot:
    """Value current holdings after the close, without changing the portfolio.

    Pass the preceding snapshot from the same run, or None for the first day.
    A zero return denominator gives None. Older marks are valuation-only and
    require explicit opt-in. They never produce a bar, order or execution.
    """
    if context.phase != "close":
        raise ValueError("daily valuation requires a close context")
    if type(allow_stale) is not bool:
        raise TypeError("allow_stale must be a boolean")
    day = context.clock
    start = portfolio.starting_cash
    if previous is not None:
        if previous.date >= day:
            raise ValueError("previous snapshot must precede the valuation date")
        if previous.starting_cash != start:
            raise ValueError("previous snapshot has different starting capital")
    base = start if previous is None else previous.equity
    cash = portfolio.cash  # Executed fees are already included.
    positions = []
    market_value = Decimal(0)
    with localcontext(_MONEY) as arithmetic:
        for ticker, quantity in sorted(portfolio.positions.items()):
            bars = context.history.trailing(ticker, 1)
            if not bars:
                raise MissingValuationError(f"{ticker}: no known close on {day}")
            bar = bars[0]
            if bar.ticker != ticker or bar.date > day:
                raise MissingValuationError(f"{ticker}: invalid mark source for {day}")
            if bar.date < day and not allow_stale:
                raise MissingValuationError(
                    f"{ticker}: missing close on {day}, last seen {bar.date}"
                )
            _validate_money(f"{ticker} close", bar.close)
            if bar.close == 0:
                raise ValueError(f"{ticker} close must be positive")
            value = quantity * bar.close
            positions.append(PositionValue(ticker, quantity, bar.date, bar.close, value))
            market_value += value

        equity = cash + market_value
        pnl = equity - start
        change = equity - base
        # Only the dimensionless ratio may round, e.g. when dividing by 3.
        arithmetic.traps[Inexact] = False
        daily_return = change / base if base != 0 else None

    return DailySnapshot(
        date=day,
        starting_cash=start,
        cash=cash,
        positions=tuple(positions),
        market_value=market_value,
        equity=equity,
        cumulative_pnl=pnl,
        daily_return=daily_return,
    )
