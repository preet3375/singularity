# Exchange

## Purpose
Simulated stock exchange for **Singularity** (virtual money only). Provides a direct Python interface (`exchange.Exchange`) for submitting, canceling, and matching orders without HTTP or web servers.

## Design Decisions (Part 1.1)
- **Single stock only**: The exchange simulates one stock (default symbol `"SING"`), so order and market-data methods do not take a ticker argument.
- **Integer units**: All prices and cash balances are integers in **paise** (`1 INR = 100 paise`). All share quantities are whole-number integers (`>= 1` for orders, `>= 0` for balances).
- **Idempotent order submission**: `submit_limit_order` requires a caller-provided `client_order_id`. Retrying the same `(trader_id, client_order_id)` returns the existing order snapshot instead of creating a duplicate order.
- **Read-only return values**: Every query or command returns an immutable/copied snapshot (data model classes will be implemented in Part 1.2). Callers can never mutate internal exchange state.
- **Fill notifications**: Traders can receive fills via push callbacks (`subscribe_fills`) or by draining unread fill events (`poll_fills`).

## Planned Parts
- **Part 1.1 (Current)**: Package setup, domain exceptions (`errors.py`), and `Exchange` interface contract (`interface.py`).
- **Part 1.2**: Immutable data models (Order, Trade, Account, Depth, Fill).
- **Part 1.3+**: Order book (price-time priority), matching engine, order management, and full validation suite.

---

## Exceptions (`exchange/errors.py`)
All exceptions inherit from `ExchangeError`:
- `InvalidOrderError`: Invalid order/query parameters, duplicate registration, invalid state transitions, or conflicting `client_order_id` reuse.
- `InsufficientCashError`: Trader does not have enough available cash (in paise) to fund a `BUY` order.
- `InsufficientSharesError`: Trader does not have enough available whole shares to fund a `SELL` order.
- `UnknownTraderError`: Operation references a `trader_id` that has not been registered.
- `UnknownOrderError`: Operation references an `order_id` that does not exist.
- `SelfTradeError`: Incoming order would match against a resting order belonging to the same trader.

---

## `Exchange` Contract (`exchange/interface.py`)

### `register_trader(trader_id: str, initial_cash_paise: int, initial_shares: int = 0)`
- **Inputs**:
  - `trader_id`: Non-empty unique string identifying the trader.
  - `initial_cash_paise`: Starting virtual cash in integer paise (`>= 0`).
  - `initial_shares`: Starting whole shares (`>= 0`, default `0`).
- **Return value**: Read-only **Account** snapshot (`trader_id`, `available_cash_paise`, `reserved_cash_paise`, `available_shares`, `reserved_shares`). (Data model defined in Part 1.2.)
- **Errors**: `InvalidOrderError` (invalid/duplicate `trader_id`, negative or non-integer balances).

### `submit_limit_order(trader_id: str, side: Literal["BUY", "SELL"], price_paise: int, quantity: int, client_order_id: str)`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `side`: `"BUY"` or `"SELL"`.
  - `price_paise`: Limit price in integer paise (`> 0`).
  - `quantity`: Whole-share quantity (`> 0`).
  - `client_order_id`: Non-empty string unique per trader for idempotent retries.
- **Return value**: Read-only **Order** snapshot (`order_id`, `client_order_id`, `trader_id`, `side`, `price_paise`, `quantity`, `filled_quantity`, `remaining_quantity`, `status`, `created_seq`). (Data model defined in Part 1.2.)
- **Errors**: `UnknownTraderError`, `InvalidOrderError`, `InsufficientCashError` (for `BUY`), `InsufficientSharesError` (for `SELL`), `SelfTradeError`.

### `cancel_order(trader_id: str, order_id: str)`
- **Inputs**:
  - `trader_id`: Registered trader ID requesting cancellation.
  - `order_id`: Exchange-assigned order ID.
- **Return value**: Read-only **Order** snapshot with updated `CANCELLED` status; any unfulfilled reserved cash or shares are released back to available balances.
- **Errors**: `UnknownTraderError`, `UnknownOrderError`, `InvalidOrderError` (order belongs to a different trader or is already filled/cancelled).

### `get_order(order_id: str)`
- **Inputs**:
  - `order_id`: Exchange-assigned order ID.
- **Return value**: Read-only **Order** snapshot.
- **Errors**: `UnknownOrderError`.

### `get_open_orders(trader_id: str)`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of read-only **Order** snapshots for all active (`OPEN` or `PARTIALLY_FILLED`) orders owned by `trader_id`.
- **Errors**: `UnknownTraderError`.

### `get_best_bid_ask()`
- **Inputs**: None.
- **Return value**: `tuple[Optional[int], Optional[int]]` containing `(best_bid_paise, best_ask_paise)`. Each element is an integer price in paise, or `None` if that side of the order book is empty.
- **Errors**: None.

### `get_depth(levels: int = 5)`
- **Inputs**:
  - `levels`: Positive integer specifying how many price levels per side to include (default `5`).
- **Return value**: Read-only **BookDepth** snapshot containing `bids` and `asks` tuples of `(price_paise, total_quantity)` levels ordered from best price outward. (Data model defined in Part 1.2.)
- **Errors**: `InvalidOrderError` (`levels <= 0` or non-integer).

### `get_account(trader_id: str)`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Read-only **Account** snapshot showing `available_cash_paise`, `reserved_cash_paise`, `available_shares`, and `reserved_shares`.
- **Errors**: `UnknownTraderError`.

### `get_trades(limit: Optional[int] = None)`
- **Inputs**:
  - `limit`: Optional positive integer limiting the result to the most recent `limit` trades.
- **Return value**: Immutable `tuple` of read-only **Trade** snapshots (`trade_id`, `buy_order_id`, `sell_order_id`, `buyer_id`, `seller_id`, `price_paise`, `quantity`, `sequence`). (Data model defined in Part 1.2.)
- **Errors**: `InvalidOrderError` (`limit is not None` and `limit <= 0` or non-integer).

### `subscribe_fills(trader_id: str, callback: Callable[[Any], None])`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `callback`: Python callable invoked with a read-only **Fill** notification whenever one of `trader_id`'s orders executes in a trade.
- **Return value**: `None`.
- **Errors**: `UnknownTraderError`, `InvalidOrderError` (`callback` is not callable).

### `poll_fills(trader_id: str)`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of unread read-only **Fill** notifications (`trade_id`, `order_id`, `client_order_id`, `side`, `price_paise`, `quantity`, `remaining_quantity`, `role`) in chronological order, clearing the trader's unread queue.
- **Errors**: `UnknownTraderError`.
