# Exchange

## Purpose
Simulated single-stock exchange for **Singularity** (virtual money only). Provides a direct, thread-safe Python interface (`exchange.Exchange`) for registering traders, submitting and cancelling limit orders, querying market data and balances, and receiving fill notifications—without HTTP or web servers.

## Design Guarantees for the Bot
- **Single stock only**: Simulates one stock (default symbol `"SING"`), so order and market-data methods do not take a ticker symbol.
- **Integer units**: All prices and cash balances are whole integers in **paise** (`1 INR = 100 paise`). All share quantities are whole-number integers (`>= 1` for orders, `>= 0` for balances). Floats and booleans are rejected.
- **Price-time priority & resting-price execution**: Orders match best price first (highest bid / lowest ask), then earliest `sequence` number. Trades always execute at the **resting (maker) order's price**; if a `BUY` order fills below its limit price, the unused reserved cash is immediately refunded to `available_cash_paise`.
- **Atomic self-trade & rejection protection**: If an incoming order would match the same trader's resting order, or fails any check, the entire request is rejected before any trade, balance change, sequence increment, or `client_order_id` consumption occurs.
- **Idempotent order submission**: `submit_limit_order` requires a per-trader `client_order_id`. Retrying the exact same `(trader_id, client_order_id)` and `(side, price_paise, quantity)` returns the current `Order` snapshot (whether `OPEN`, `PARTIALLY_FILLED`, `FILLED`, or `CANCELLED`) without creating a duplicate order. Reusing the same `client_order_id` with different parameters raises `InvalidOrderError`.
- **Frozen read-only snapshots**: `Order`, `Trade`, `Account`, `Fill`, and `BookDepth` are immutable. Bots can safely inspect or store returned objects without risking accidental state mutation.
- **Thread safety & safe callbacks**: All `Exchange` methods are serialized by an internal lock. Subscribed fill callbacks run **after** the triggering order finishes settling and the lock is released, so callbacks can safely query or place/cancel new orders without deadlocking; callback exceptions are caught and logged without corrupting state.

## Phase 1 Status
- **Part 1.1 (Done)**: Package setup, domain exceptions (`errors.py`), and `Exchange` interface contract (`interface.py`).
- **Part 1.2 (Done)**: Frozen, validated data models (`models.py`): `Side`, `OrderStatus`, `Order`, `Trade`, `Account`.
- **Part 1.3 (Done)**: Single-stock `OrderBook` (`order_book.py`) with price-time priority, lazy cancellation, quantity reduction, and `BookDepth`.
- **Part 1.4 (Done)**: Account balance functions (`accounts.py`) and `MatchingEngine` (`matching.py`) with price-time matching, price improvement refunds, and atomic self-trade rejection.
- **Part 1.5 (Done)**: Complete `Exchange` facade (`interface.py`), `Fill` notifications, and interactive `demo.py`.
- **Part 1.6 (Done)**: Full-interface integration, randomized invariant, concurrency, race, bad-input, and callback validation (`tests/test_integration.py`), plus final bot interface reference.

---

## Quick Usage (Bot Entry Point)

```python
from exchange import Exchange, Side

ex = Exchange(symbol="SING")
ex.register_trader("mm_bot", initial_cash_paise=1_000_000, initial_shares=100)
ex.subscribe_fills("mm_bot", lambda fill: print(fill))

order = ex.submit_limit_order(
    trader_id="mm_bot",
    side=Side.BUY,
    price_paise=10_000,
    quantity=5,
    client_order_id="bot-1",
)
```

---

## Data Models (`exchange/models.py` & `exchange/order_book.py`)
All models are frozen and raise domain exceptions from `exchange/errors.py` on invalid construction:

- **`Side`** (`StrEnum`): `Side.BUY`, `Side.SELL`.
- **`OrderStatus`** (`StrEnum`): `OrderStatus.OPEN`, `OrderStatus.PARTIALLY_FILLED`, `OrderStatus.FILLED`, `OrderStatus.CANCELLED`.
- **`Order`**: `order_id`, `client_order_id`, `trader_id`, `side`, `price_paise` (`> 0`), `quantity` (`> 0`), `remaining_quantity` (`0..quantity`), `status` (consistent with `remaining_quantity`), `sequence` (`>= 0`), plus derived property `filled_quantity` (`quantity - remaining_quantity`).
- **`Trade`**: `trade_id`, `price_paise` (`> 0`), `quantity` (`> 0`), `buyer_id`, `seller_id` (must differ from `buyer_id`), `buy_order_id`, `sell_order_id` (must differ from `buy_order_id`), `sequence` (`>= 0`).
- **`Account`**: `trader_id`, `cash_paise` (`>= 0`), `reserved_cash_paise` (`0..cash_paise`), `shares` (`>= 0`), `reserved_shares` (`0..shares`), plus derived properties `available_cash_paise` and `available_shares`.
- **`Fill`**: `trade_id`, `order_id`, `client_order_id`, `trader_id`, `side`, `price_paise`, `quantity`, `remaining_quantity`, `sequence`, `role` (`"MAKER"` or `"TAKER"`).
- **`BookDepth`** (`NamedTuple`): `bids` (`tuple[tuple[int, int], ...]`, highest price first) and `asks` (`tuple[tuple[int, int], ...]`, lowest price first), each element `(price_paise, total_quantity)`.

---

## Exceptions (`exchange/errors.py`)
All exceptions inherit from `ExchangeError`:
- `InvalidOrderError`: Invalid order/query/constructor parameters, duplicate trader registration, wrong-owner cancel, cancelling a closed order, or conflicting `client_order_id` reuse.
- `InsufficientCashError`: Trader lacks available cash (in paise) for a `BUY` order, or negative cash balance on registration.
- `InsufficientSharesError`: Trader lacks available whole shares for a `SELL` order, or negative share balance on registration.
- `UnknownTraderError`: Operation references an unregistered or invalid `trader_id`.
- `UnknownOrderError`: Operation references an `order_id` that does not exist.
- `SelfTradeError`: Incoming order would match against the same trader's resting order.

---

## `Exchange` Interface Reference (`exchange/interface.py`)

### `Exchange(symbol: str = "SING")`
- **Inputs**:
  - `symbol`: Non-empty string ticker identifier (default `"SING"`), exposed as `ex.symbol`.
- **Errors**: `InvalidOrderError` if `symbol` is not a non-empty string.

### `register_trader(trader_id: str, initial_cash_paise: int, initial_shares: int = 0) -> Account`
- **Inputs**:
  - `trader_id`: Non-empty unique string identifying the trader or bot.
  - `initial_cash_paise`: Starting virtual cash in integer paise (`>= 0`).
  - `initial_shares`: Starting whole shares (`>= 0`, default `0`).
- **Return value**: Frozen `Account` snapshot.
- **Errors**: `InvalidOrderError` (invalid/duplicate `trader_id` or non-integer balances), `InsufficientCashError` (`initial_cash_paise < 0`), `InsufficientSharesError` (`initial_shares < 0`).

### `submit_limit_order(trader_id: str, side: Side, price_paise: int, quantity: int, client_order_id: str) -> Order`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `side`: `Side.BUY` or `Side.SELL`.
  - `price_paise`: Limit price in integer paise (`> 0`).
  - `quantity`: Whole-share quantity (`> 0`).
  - `client_order_id`: Non-empty string unique per trader for idempotent retries.
- **Return value**: Frozen `Order` snapshot reflecting matching results (`OPEN`, `PARTIALLY_FILLED`, or `FILLED`). On exact `(trader_id, client_order_id, side, price_paise, quantity)` retry, returns the latest `Order` snapshot of that order.
- **Errors**: `UnknownTraderError`, `InvalidOrderError`, `InsufficientCashError` (for `Side.BUY`), `InsufficientSharesError` (for `Side.SELL`), `SelfTradeError`.

### `cancel_order(trader_id: str, order_id: str) -> Order`
- **Inputs**:
  - `trader_id`: Registered trader ID owning the order.
  - `order_id`: Exchange-assigned order ID.
- **Return value**: Frozen `Order` snapshot with `OrderStatus.CANCELLED`; any unfulfilled reserved cash or shares are released back to available balances.
- **Errors**: `UnknownTraderError`, `UnknownOrderError`, `InvalidOrderError` (order belongs to a different trader or is already `FILLED` or `CANCELLED`).

### `get_order(order_id: str) -> Order`
- **Inputs**:
  - `order_id`: Exchange-assigned order ID (works for open, partially filled, filled, and cancelled orders).
- **Return value**: Frozen `Order` snapshot.
- **Errors**: `UnknownOrderError`.

### `get_open_orders(trader_id: str) -> tuple[Order, ...]`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of frozen `Order` snapshots (`OPEN` or `PARTIALLY_FILLED`) owned by `trader_id`, sorted by ascending `sequence`.
- **Errors**: `UnknownTraderError`.

### `get_best_bid_ask() -> tuple[Optional[int], Optional[int]]`
- **Inputs**: None.
- **Return value**: `(best_bid_paise, best_ask_paise)` as integers in paise, with `None` if that side of the book is empty.
- **Errors**: None.

### `get_depth(levels: int = 5) -> BookDepth`
- **Inputs**:
  - `levels`: Positive integer specifying maximum price levels per side (default `5`).
- **Return value**: Frozen `BookDepth(bids, asks)` containing `(price_paise, total_quantity)` pairs ordered best price outward.
- **Errors**: `InvalidOrderError` (`levels <= 0` or non-integer).

### `get_account(trader_id: str) -> Account`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Frozen `Account` snapshot showing total, reserved, and derived available cash (`paise`) and whole shares.
- **Errors**: `UnknownTraderError`.

### `get_trades(limit: Optional[int] = None) -> tuple[Trade, ...]`
- **Inputs**:
  - `limit`: Optional positive integer limiting the result to the most recent `limit` trades (`None` returns all trades).
- **Return value**: Immutable `tuple` of frozen `Trade` snapshots in chronological execution order.
- **Errors**: `InvalidOrderError` (`limit is not None` and `limit <= 0` or non-integer).

### `subscribe_fills(trader_id: str, callback: Callable[[Fill], None]) -> None`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `callback`: Callable accepting one `Fill` argument. Invoked outside the exchange lock after the triggering order completes; exceptions raised by a callback are caught and logged without affecting state or other callbacks.
- **Return value**: `None`.
- **Errors**: `UnknownTraderError`, `InvalidOrderError` (`callback` is not callable).

### `poll_fills(trader_id: str) -> tuple[Fill, ...]`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of unread frozen `Fill` notifications in execution order, clearing the trader's unread queue. Works independently of `subscribe_fills` (every fill is queued here regardless of callbacks).
- **Errors**: `UnknownTraderError`.
