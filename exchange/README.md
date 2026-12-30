<div align="center">

# Singularity Stock Exchange

A Python stock exchange simulator with an order book, matching engine, and terminal demo.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python)

*Virtual money only · One stock · No database or server required*

</div>

---

## Overview

Singularity simulates a basic stock market where traders place **BUY** and **SELL** orders. The exchange automatically matches compatible orders, transfers virtual cash and shares, and records trades.

The project has two systems:

| System | Purpose | Status |
|---|---|---|
| **1. Stock Exchange** | Accept, match, cancel, and track orders | Complete |
| **2. Market-Making Bot** | Quote through the Event Horizon simulator | [Implemented](../bots/README.md) |

The account-based examples below use direct Python calls. For the submission
server, run `python -m exchange.main --port 9000`. It speaks newline-delimited
JSON over TCP. The [submission checks](../submission/README.md) run a separate
simulator for the bot and test four connections to this server.

### What can the exchange do?

- Register traders with virtual cash and shares.
- Place and cancel buy/sell orders.
- Automatically match orders at the best available price.
- Prevent spending cash or selling shares already committed to orders.
- Show balances, pending orders, market depth, and trade history.
- Send notifications when orders are filled.
- Safely handle duplicate requests and simultaneous operations.

## Run the demo

**Requirements:** Python 3.11 or newer.

Open a terminal in the **repository root** (the folder containing `exchange/`) and run:

```bash
python -m exchange.demo
```

The terminal menu lets you:

| Option | Action |
|:---:|---|
| 1 | Register a trader |
| 2 | Place a BUY order |
| 3 | Place a SELL order |
| 4 | Cancel an order |
| 5 | View the order book |
| 6 | View trader balances and orders |
| 7 | View recent trades |
| 8 | Exit |

### Example trade

Use the demo menu to enter these values:

1. **Register Alice:** option `1` → ID `alice`, cash `100000`, shares `0`.
2. **Register Bob:** option `1` → ID `bob`, cash `0`, shares `10`.
3. **Bob sells:** option `3` → `bob`, price `10000`, quantity `5`; press Enter for the optional order ID.
4. **Alice buys:** option `2` → `alice`, price `10200`, quantity `8`; press Enter for the optional order ID.
5. **Check trades:** option `7`.

**Result:** Alice buys **5 shares at ₹100 each** from Bob. Her remaining order for **3 shares at ₹102** stays open until it matches or is cancelled.

Prices and cash are entered in **paise**: `10000` = ₹100, and `100000` = ₹1,000.

## How matching works

Two limits cross when the buyer's maximum price is **at least** the seller's minimum price.
Market orders consume the opposite side immediately. Use the Python API or
the [Guide 02 file replay](guide02/README.md) for markets. The demo menu accepts limits.

```text
Bob:   SELL 5 shares @ ₹100  ──┐
                               ├──► TRADE: 5 shares @ ₹100
Alice: BUY  8 shares @ ₹102  ──┘

Alice's remaining BUY 3 @ ₹102 stays in the order book.
```

**Three important rules:**

- **Best price first:** highest BUY and lowest SELL get priority.
- **First come, first served:** orders at the same price are processed in arrival order.
- **Maker price:** the trade uses the price of the order already waiting in the book. In this example, Bob's ₹100.

The exchange reserves cash for open BUY orders and shares for open SELL orders. Cancelling an order releases anything still reserved. A trader cannot match against their own order.

## Project structure

```text
exchange/
├── guide02/           # Account-free file replay, fixtures and worksheet
├── validation/        # Member 3 checks of the backtester and data pipeline
├── interface.py       # Main Exchange class: public entry point
├── matching.py        # Matches compatible buy/sell orders
├── order_book.py      # Stores and prioritizes waiting orders
├── accounts.py        # Handles cash, shares, and reservations
├── models.py          # Defines orders, trades, accounts, etc.
├── errors.py          # Custom error types
├── demo.py            # Interactive terminal demo
├── __init__.py        # Makes exchange features importable
├── tests/             # Automated tests
└── README.md          # This guide
```

**How the pieces connect:**

```text
Demo / Future Bot
       ↓
interface.py (Exchange)
       ↓
matching.py ↔ order_book.py
       ↓
accounts.py (cash and shares)

models.py and errors.py support these components.
```

Use **`Exchange` from `interface.py`** to interact with the system. Other files handle the internal logic.

## Using the exchange in Python

```python
from exchange import Exchange, Side

exchange = Exchange()

exchange.register_trader("alice", initial_cash_paise=100000)
exchange.register_trader("bob", initial_cash_paise=0, initial_shares=10)

exchange.submit_limit_order("bob", Side.SELL, 10000, 5, "bob-1")
exchange.submit_limit_order("alice", Side.BUY, 10200, 8, "alice-1")

print(exchange.get_trades())
print(exchange.get_account("alice"))
print(exchange.get_best_bid_ask())
```

### Useful Methods

| Method | What it does |
|---|---|
| `register_trader(...)` | Create a trader account |
| `submit_limit_order(...)` | Place a buy or sell order |
| `submit_market_order(trader_id, side, quantity, client_order_id)` | Sweep available makers and expire any remainder |
| `cancel_order(...)` | Cancel an open order |
| `get_order(...)` | Find an order, including filled ones |
| `get_open_orders(...)` | List a trader's active orders |
| `get_best_bid_ask()` | Show the best buy/sell prices |
| `get_depth(...)` | Show waiting shares at each price |
| `get_account(...)` | Check cash and shares |
| `get_trades(...)` | View trade history |
| `subscribe_fills(...)` | Receive fill notifications automatically |
| `poll_fills(...)` | Collect unread fill notifications |

Duplicate submissions with the same trader ID, client order ID, and order details return the original order instead of creating another one.

## Testing

Install pytest if needed:

```bash
python -m pip install pytest
```

Run all tests from the repository root:

```bash
python -m pytest -v
```

Run integration tests only:

```bash
python -m pytest exchange/tests/test_integration.py -v
```

Market buys must cover the entire executable cost at current ask prices.
Market sells reserve the full request and immediately release unsold shares.
Insufficient funds, insufficient inventory or a self-match reject the whole
request before trading. A market snapshot has `is_market=True`, zero as a
placeholder price and status `FILLED` or `EXPIRED`. The latter retains the
unfilled count in `remaining_quantity`. Fill prices are always positive.

See [Week 1 results](guide02/VALIDATION.md) for the original 93 tests,
market coverage, exact outputs and stress measurements.

## Next steps

Complete the manual worksheet and independent review before Week 2 Contract 2 networking.

### Current Scope

This is a **simulation**, not a real brokerage. It supports one stock per exchange instance, stores everything in memory, and has no HTTP API or database. Data is lost when the program exits.


