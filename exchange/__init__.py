"""Singularity simulated stock exchange package."""

from exchange.accounts import (
    release_cash,
    release_for_order,
    release_shares,
    reserve_cash,
    reserve_for_order,
    reserve_shares,
    settle_trade,
)
from exchange.errors import (
    ExchangeError,
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    SelfTradeError,
    UnknownOrderError,
    UnknownTraderError,
)
from exchange.interface import Exchange, FillCallback
from exchange.matching import MatchingEngine, MatchResult
from exchange.models import Account, Fill, Order, OrderStatus, Side, Trade
from exchange.order_book import BookDepth, OrderBook

__all__ = [
    "Account",
    "BookDepth",
    "Exchange",
    "ExchangeError",
    "Fill",
    "FillCallback",
    "InsufficientCashError",
    "InsufficientSharesError",
    "InvalidOrderError",
    "MatchResult",
    "MatchingEngine",
    "Order",
    "OrderBook",
    "OrderStatus",
    "SelfTradeError",
    "Side",
    "Trade",
    "UnknownOrderError",
    "UnknownTraderError",
    "release_cash",
    "release_for_order",
    "release_shares",
    "reserve_cash",
    "reserve_for_order",
    "reserve_shares",
    "settle_trade",
]
