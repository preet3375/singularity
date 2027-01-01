"""Repeatable single-stock simulation runner with deterministic seeding."""

from typing import Callable, Optional, Sequence

import numpy as np
import pandas as pd

from bots.exchange_client import ExchangeClient
from bots.price_source import PriceSource, RandomWalkPriceSource
from bots.traders import SimulatedTrader
from exchange import Exchange, UnknownTraderError

StepHook = Callable[[int, int], None]

SIMULATION_COLUMNS = [
    "step",
    "fair_price",
    "best_bid",
    "best_ask",
    "mid",
    "spread",
    "trades_this_step",
    "cumulative_trades",
    "rejected_orders",
]


class Simulation:
    """Runs deterministic multi-trader simulation steps on a live Exchange."""

    def __init__(
        self,
        exchange: Exchange,
        price_source: PriceSource,
        traders: Sequence[SimulatedTrader],
        seed: int,
        steps: int,
        *,
        seeder_id: str = "seeder",
        seeder_cash_paise: int = 10_000_000,
        seeder_shares: int = 2_000,
        ladder_levels: int = 5,
        ladder_step_paise: int = 50,
        ladder_qty: int = 10,
        on_step: Optional[StepHook] = None,
    ) -> None:
        if not isinstance(exchange, Exchange):
            raise ValueError(f"exchange must be an Exchange instance (got {exchange!r})")
        if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
            raise ValueError(f"seed must be a non-negative integer (got {seed!r})")
        if not isinstance(steps, int) or isinstance(steps, bool) or steps < 0:
            raise ValueError(f"steps must be a non-negative integer (got {steps!r})")
        if ladder_levels < 0 or ladder_step_paise < 1 or ladder_qty < 1:
            raise ValueError("Invalid liquidity ladder parameters")

        self._exchange = exchange
        self._price_source = price_source
        self._traders = list(traders)
        self._seed = seed
        self._steps = steps
        self._seeder_id = seeder_id
        self._seeder_cash_paise = seeder_cash_paise
        self._seeder_shares = seeder_shares
        self._ladder_levels = ladder_levels
        self._ladder_step_paise = ladder_step_paise
        self._ladder_qty = ladder_qty
        self._on_step = on_step
        self._seeder_client: Optional[ExchangeClient] = None

    @property
    def seeder_id(self) -> str:
        """Trader ID used for seeding initial order-book liquidity."""
        return self._seeder_id

    def run(self, on_step: Optional[StepHook] = None) -> pd.DataFrame:
        """Seed liquidity, execute all simulation steps, and return step metrics."""
        hook = on_step if on_step is not None else self._on_step
        self._assign_derived_generators()
        self._ensure_traders_registered()
        self._seed_liquidity()

        rows: list[dict[str, object]] = []
        cumulative_trades = len(self._exchange.get_trades())

        for step in range(self._steps):
            fair_price = self._price_source.next_price(step)
            trades_before = len(self._exchange.get_trades())
            rejected_this_step = 0

            for trader in self._traders:
                outcome = trader.act(fair_price)
                rejected_this_step += outcome.rejected

            if hook is not None:
                hook(step, fair_price)

            trades_after = len(self._exchange.get_trades())
            trades_this_step = trades_after - trades_before
            cumulative_trades = trades_after

            best_bid, best_ask = self._exchange.get_best_bid_ask()
            if best_bid is not None and best_ask is not None:
                mid: Optional[float] = (best_bid + best_ask) / 2
                spread: Optional[int] = best_ask - best_bid
            else:
                mid = None
                spread = None

            rows.append(
                {
                    "step": step,
                    "fair_price": fair_price,
                    "best_bid": best_bid,
                    "best_ask": best_ask,
                    "mid": mid,
                    "spread": spread,
                    "trades_this_step": trades_this_step,
                    "cumulative_trades": cumulative_trades,
                    "rejected_orders": rejected_this_step,
                }
            )

        return pd.DataFrame(rows, columns=SIMULATION_COLUMNS)

    def _assign_derived_generators(self) -> None:
        master = np.random.SeedSequence(self._seed)
        need_price_rng = (
            isinstance(self._price_source, RandomWalkPriceSource)
            and not self._price_source.has_explicit_seed
        )
        total_children = len(self._traders) + (1 if need_price_rng else 0)
        if total_children == 0:
            return

        children = master.spawn(total_children)
        idx = 0
        if need_price_rng and isinstance(self._price_source, RandomWalkPriceSource):
            self._price_source.set_rng(np.random.default_rng(children[0]))
            idx = 1

        for trader in self._traders:
            trader.set_rng(np.random.default_rng(children[idx]))
            idx += 1

    def _ensure_traders_registered(self) -> None:
        for trader in self._traders:
            try:
                self._exchange.get_account(trader.trader_id)
            except UnknownTraderError:
                trader.register()

    def _seed_liquidity(self) -> None:
        if self._seeder_client is None:
            self._seeder_client = ExchangeClient(self._exchange, self._seeder_id)
            try:
                self._exchange.get_account(self._seeder_id)
            except UnknownTraderError:
                self._seeder_client.register(
                    cash_paise=self._seeder_cash_paise,
                    shares=self._seeder_shares,
                )

        center = self._price_source.current_price
        seen_bids: set[int] = set()
        for level in range(1, self._ladder_levels + 1):
            offset = level * self._ladder_step_paise
            bid_price = max(1, center - offset)
            ask_price = center + offset

            if bid_price < center and bid_price not in seen_bids:
                seen_bids.add(bid_price)
                self._seeder_client.place_bid(bid_price, self._ladder_qty)
            self._seeder_client.place_ask(ask_price, self._ladder_qty)
