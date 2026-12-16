"""Domain exceptions raised by the Singularity simulated exchange."""


class ExchangeError(Exception):
    """Base exception for all Singularity exchange errors."""


class InvalidOrderError(ExchangeError):
    """Raised when an order or query has invalid parameters (price, quantity, side, or state)."""


class InsufficientCashError(ExchangeError):
    """Raised when a trader lacks enough available cash (in paise) for a buy order."""


class InsufficientSharesError(ExchangeError):
    """Raised when a trader lacks enough available whole shares for a sell order."""


class UnknownTraderError(ExchangeError):
    """Raised when an operation references an unregistered trader ID."""


class UnknownOrderError(ExchangeError):
    """Raised when an operation references an order ID that does not exist."""


class SelfTradeError(ExchangeError):
    """Raised when an incoming order would match against the same trader's resting order."""
