"""Simulated opponent traders interacting via ExchangeClient."""

from dataclasses import dataclass
from typing import Optional, Protocol, runtime_checkable

import numpy as np

from bots.exchange_client import ExchangeClient
from exchange import Account, Exchange, Side


@dataclass(frozen=True)
class NoiseTraderConfig:
    """Configuration parameters for a NoiseTrader."""

    initial_cash_paise: int = 500_000
    initial_shares: int = 100
    order_prob: float = 0.70
    cancel_prob: float = 0.25
    max_offset_paise: int = 200
    tick_size_paise: int = 25
    min_qty: int = 1
    max_qty: int = 5

    def __post_init__(self) -> None:
        if self.initial_cash_paise < 0 or self.initial_shares < 0:
            raise ValueError("Initial cash and shares must be non-negative")
        if not (0.0 <= self.order_prob <= 1.0) or not (0.0 <= self.cancel_prob <= 1.0):
            raise ValueError("Probabilities must be between 0.0 and 1.0")
        if self.tick_size_paise < 1 or self.max_offset_paise < 0:
            raise ValueError("tick_size_paise must be >= 1 and max_offset_paise >= 0")
        if self.min_qty < 1 or self.max_qty < self.min_qty:
            raise ValueError("Quantity bounds must satisfy 1 <= min_qty <= max_qty")


@dataclass(frozen=True)
class TakerTraderConfig:
    """Configuration parameters for a TakerTrader."""

    initial_cash_paise: int = 500_000
    initial_shares: int = 100
    trade_prob: float = 0.35
    slippage_paise: int = 100
    min_qty: int = 1
    max_qty: int = 5

    def __post_init__(self) -> None:
        if self.initial_cash_paise < 0 or self.initial_shares < 0:
            raise ValueError("Initial cash and shares must be non-negative")
        if not (0.0 <= self.trade_prob <= 1.0):
            raise ValueError("trade_prob must be between 0.0 and 1.0")
        if self.slippage_paise < 0:
            raise ValueError("slippage_paise must be non-negative")
        if self.min_qty < 1 or self.max_qty < self.min_qty:
            raise ValueError("Quantity bounds must satisfy 1 <= min_qty <= max_qty")


@dataclass(frozen=True)
class TraderStepOutcome:
    """Summary of one trader's actions during a single simulation step."""

    submitted: int = 0
    cancelled: int = 0
    rejected: int = 0


@runtime_checkable
class SimulatedTrader(Protocol):
    """Common interface expected by Simulation for opponent traders."""

    @property
    def trader_id(self) -> str:
        """Unique trader identifier."""

    @property
    def client(self) -> ExchangeClient:
        """ExchangeClient owned by this trader."""

    @property
    def rejected_count(self) -> int:
        """Cumulative count of exchange-rejected orders for this trader."""

    def set_rng(self, rng: np.random.Generator) -> None:
        """Assign this trader's derived NumPy random generator."""

    def register(self) -> Account:
        """Register this trader on the exchange."""

    def act(self, fair_price_paise: int) -> TraderStepOutcome:
        """Perform one simulation step of quoting/cancelling/taking."""


class NoiseTrader:
    """Places limit orders near fair price and occasionally cancels old orders."""

    def __init__(
        self,
        exchange: Exchange,
        trader_id: str,
        config: Optional[NoiseTraderConfig] = None,
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        self._client = ExchangeClient(exchange, trader_id)
        self._config = config if config is not None else NoiseTraderConfig()
        self._rng = rng if rng is not None else np.random.default_rng(0)
        self._rejected_count = 0

    @property
    def trader_id(self) -> str:
        return self._client.trader_id

    @property
    def client(self) -> ExchangeClient:
        return self._client

    @property
    def config(self) -> NoiseTraderConfig:
        return self._config

    @property
    def rejected_count(self) -> int:
        return self._rejected_count

    def set_rng(self, rng: np.random.Generator) -> None:
        """Assign a derived random generator from the simulation master seed."""
        self._rng = rng

    def register(self) -> Account:
        """Register this NoiseTrader on the exchange with its configured balances."""
        return self._client.register(
            cash_paise=self._config.initial_cash_paise,
            shares=self._config.initial_shares,
        )

    def act(self, fair_price_paise: int) -> TraderStepOutcome:
        """Possibly cancel one old order and possibly submit one limit quote."""
        submitted = 0
        cancelled = 0
        rejected = 0

        open_orders = self._client.open_orders
        if open_orders and float(self._rng.random()) < self._config.cancel_prob:
            victim_idx = int(self._rng.integers(0, len(open_orders)))
            cancel_res = self._client.cancel(open_orders[victim_idx].order_id)
            cancelled += cancel_res.cancelled_count

        if float(self._rng.random()) < self._config.order_prob:
            side = Side.BUY if int(self._rng.integers(0, 2)) == 0 else Side.SELL
            max_ticks = self._config.max_offset_paise // self._config.tick_size_paise
            tick_offset = (
                int(self._rng.integers(-max_ticks, max_ticks + 1))
                if max_ticks > 0
                else 0
            )
            price = max(1, fair_price_paise + tick_offset * self._config.tick_size_paise)
            qty = int(self._rng.integers(self._config.min_qty, self._config.max_qty + 1))

            res = (
                self._client.place_bid(price, qty)
                if side is Side.BUY
                else self._client.place_ask(price, qty)
            )
            submitted = 1
            if not res.ok:
                rejected = 1
                self._rejected_count += 1

        self._client.drain_fills()
        return TraderStepOutcome(submitted=submitted, cancelled=cancelled, rejected=rejected)


class TakerTrader:
    """Occasionally sends aggressive limit orders that cross the current spread."""

    def __init__(
        self,
        exchange: Exchange,
        trader_id: str,
        config: Optional[TakerTraderConfig] = None,
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        self._client = ExchangeClient(exchange, trader_id)
        self._config = config if config is not None else TakerTraderConfig()
        self._rng = rng if rng is not None else np.random.default_rng(0)
        self._rejected_count = 0

    @property
    def trader_id(self) -> str:
        return self._client.trader_id

    @property
    def client(self) -> ExchangeClient:
        return self._client

    @property
    def config(self) -> TakerTraderConfig:
        return self._config

    @property
    def rejected_count(self) -> int:
        return self._rejected_count

    def set_rng(self, rng: np.random.Generator) -> None:
        """Assign a derived random generator from the simulation master seed."""
        self._rng = rng

    def register(self) -> Account:
        """Register this TakerTrader on the exchange with its configured balances."""
        return self._client.register(
            cash_paise=self._config.initial_cash_paise,
            shares=self._config.initial_shares,
        )

    def act(self, fair_price_paise: int) -> TraderStepOutcome:
        """Occasionally cross the spread against the best resting opposite quote."""
        if float(self._rng.random()) >= self._config.trade_prob:
            self._client.drain_fills()
            return TraderStepOutcome()

        snap = self._client.snapshot(depth_levels=1)
        side = Side.BUY if int(self._rng.integers(0, 2)) == 0 else Side.SELL

        if side is Side.BUY and snap.best_ask_paise is not None:
            price = snap.best_ask_paise + self._config.slippage_paise
        elif side is Side.SELL and snap.best_bid_paise is not None:
            price = max(1, snap.best_bid_paise - self._config.slippage_paise)
        else:
            self._client.drain_fills()
            return TraderStepOutcome()

        qty = int(self._rng.integers(self._config.min_qty, self._config.max_qty + 1))
        res = (
            self._client.place_bid(price, qty)
            if side is Side.BUY
            else self._client.place_ask(price, qty)
        )
        rejected = 0
        if not res.ok:
            rejected = 1
            self._rejected_count += 1

        self._client.drain_fills()
        return TraderStepOutcome(submitted=1, cancelled=0, rejected=rejected)
