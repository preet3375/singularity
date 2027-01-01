"""Singularity market-making bot package."""

from bots.exchange_client import (
    CancelAllResult,
    CancelResult,
    ExchangeClient,
    MarketSnapshot,
    OrderResult,
)
from bots.price_source import PriceSource, RandomWalkPriceSource
from bots.simulation import SIMULATION_COLUMNS, Simulation, StepHook
from bots.traders import (
    NoiseTrader,
    NoiseTraderConfig,
    SimulatedTrader,
    TakerTrader,
    TakerTraderConfig,
    TraderStepOutcome,
)

__all__ = [
    "CancelAllResult",
    "CancelResult",
    "ExchangeClient",
    "MarketSnapshot",
    "NoiseTrader",
    "NoiseTraderConfig",
    "OrderResult",
    "PriceSource",
    "RandomWalkPriceSource",
    "SIMULATION_COLUMNS",
    "SimulatedTrader",
    "Simulation",
    "StepHook",
    "TakerTrader",
    "TakerTraderConfig",
    "TraderStepOutcome",
]
