"""Singularity simulated stock exchange package."""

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
from exchange.models import Account, Order, OrderStatus, Side, Trade
from exchange.order_book import BookDepth, OrderBook

__all__ = [
    "Account",
    "BookDepth",
    "Exchange",
    "ExchangeError",
    "FillCallback",
    "InsufficientCashError",
    "InsufficientSharesError",
    "InvalidOrderError",
    "Order",
    "OrderBook",
    "OrderStatus",
    "SelfTradeError",
    "Side",
    "Trade",
    "UnknownOrderError",
    "UnknownTraderError",
]
