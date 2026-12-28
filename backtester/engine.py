"""Chronological, in-memory simulation over observed market sessions."""

import hashlib
import json
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal

from .data_loader import PriceBar
from .execution import CloseOrder, Rejection
from .history import DecisionContext, decision_contexts
from .portfolio import Fill, Portfolio
from .rebalance import OrderResult, execute_rebalance, plan_rebalance
from .valuation import DailySnapshot, value_portfolio


Strategy = Callable[[DecisionContext], Mapping[str, Decimal | int | float] | None]


@dataclass(frozen=True, slots=True)
class RunConfig:
    starting_cash: Decimal
    lookback: int
    slippage_bps: Decimal | int
    fee_bps: Decimal | int
    strategy_id: str


@dataclass(frozen=True, slots=True)
class SessionResult:
    """Orders attempted at this open, closing valuation and new orders, in order."""

    opening_results: tuple[OrderResult, ...]
    snapshot: DailySnapshot
    queued: tuple[CloseOrder, ...]


@dataclass(frozen=True, slots=True)
class BacktestResult:
    sessions: tuple[SessionResult, ...]
    config: RunConfig
    input_sha256: str

    @property
    def daily(self) -> tuple[DailySnapshot, ...]:
        """Dated balances, marks, equity, cumulative P&L and fractional returns."""
        return tuple(day.snapshot for day in self.sessions)

    @property
    def fills(self) -> tuple[Fill, ...]:
        return tuple(
            result.outcome
            for day in self.sessions
            for result in day.opening_results
            if isinstance(result.outcome, Fill)
        )

    @property
    def rejections(self) -> tuple[OrderResult, ...]:
        return tuple(
            result
            for day in self.sessions
            for result in day.opening_results
            if isinstance(result.outcome, Rejection)
        )

    @property
    def expired_orders(self) -> tuple[CloseOrder, ...]:
        """Only orders queued at the final close have no following open."""
        return self.sessions[-1].queued if self.sessions else ()


def _opening_prices(
    context: DecisionContext, pending: tuple[CloseOrder, ...]
) -> dict[str, Decimal]:
    # A history window can end on an earlier session when a ticker is absent.
    opens = {}
    for order in pending:
        bars = context.history.trailing(order.ticker, 1)
        if bars and bars[0].date == context.clock:
            opens[order.ticker] = bars[0].open
    return opens


def run_backtest(
    bars: Iterable[PriceBar],
    strategy_factory: Callable[[], Strategy],
    *,
    starting_cash: Decimal,
    lookback: int,
    slippage_bps: Decimal | int,
    fee_bps: Decimal | int,
    strategy_id: str | None = None,
) -> BacktestResult:
    """Run one fresh strategy and portfolio over date-ordered bars.

    The factory must create an independent callback per run. Only that callback
    receives the bounded close context. Execution receives today's opens only.
    """
    portfolio = Portfolio(starting_cash)
    strategy = strategy_factory()
    if not callable(strategy):
        raise TypeError("strategy_factory must return a callable strategy")

    if strategy_id is None:
        strategy_id = getattr(strategy_factory, "__qualname__", type(strategy_factory).__qualname__)
    if not isinstance(strategy_id, str) or not strategy_id.strip():
        raise ValueError("strategy_id must be a nonblank string")
    config = RunConfig(starting_cash, lookback, slippage_bps, fee_bps, strategy_id)
    digest = hashlib.sha256()

    def observed_bars() -> Iterator[PriceBar]:
        # Hash the actual stream without rereading it or exposing future rows.
        for bar in bars:
            numbers = (bar.open, bar.high, bar.low, bar.close, bar.volume)
            # Decimal exponent case otherwise depends on the caller's context.
            row = [bar.date.isoformat(), bar.ticker, *(str(n).upper() for n in numbers)]
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            digest.update((line + "\n").encode("utf-8"))
            yield bar

    sessions: list[SessionResult] = []
    for context in decision_contexts(observed_bars(), lookback=lookback, phase="close"):
        prior = sessions[-1] if sessions else None
        results = ()
        if prior and prior.queued:
            results = execute_rebalance(
                portfolio,
                prior.queued,
                previous_session=prior.snapshot.date,
                session=context.clock,
                opens=_opening_prices(context, prior.queued),
                slippage_bps=slippage_bps,
                fee_bps=fee_bps,
            )

        snapshot = value_portfolio(portfolio, context, previous=prior.snapshot if prior else None)
        weights = strategy(context)
        queued = plan_rebalance(portfolio, context, weights)
        sessions.append(SessionResult(results, snapshot, queued))

    return BacktestResult(tuple(sessions), config, digest.hexdigest())
