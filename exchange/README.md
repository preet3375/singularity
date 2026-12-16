# Exchange

## Purpose
Simulated stock exchange for **Singularity** (virtual money only). Provides a direct Python interface (classes and methods) for submitting, canceling, and matching orders without HTTP or web servers.

## Planned Parts
- **Data Models**: Core structures for orders, trades, order book levels, and accounts/balances.
- **Order Book**: Price-time priority book maintaining buy (bid) and sell (ask) queues.
- **Matching Engine**: Matches incoming orders against resting orders in the book and generates trade executions.
- **Order Management & Python Interface**: Public Python API for bots and other components to place, cancel, and query orders and market state.
- **Validation**: Input checks, balance/position checks, and test suite in `exchange/tests/`.
