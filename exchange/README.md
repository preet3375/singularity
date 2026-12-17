# Exchange

## Purpose
Simulated stock exchange for **Singularity** (virtual money only). Provides a direct Python interface (`exchange.Exchange`) for submitting, canceling, and matching orders without HTTP or web servers.

## Design Decisions
- **Single stock only**: The exchange simulates one stock (default symbol `"SING"`), so order and market-data methods do not take a ticker argument.
- **Integer units**: All prices and cash balances are integers in **paise** (`1 INR = 100 paise`). All share quantities are whole-number integers (`>= 1` for orders, `>= 0` for balances).
- **Sequence ordering**: Monotonically increasing integer sequence numbers (not wall-clock timestamps) determine price-time priority.
- **Idempotent order submission**: `submit_limit_order` requires a caller-provided `client_order_id`. Retrying the same `(trader_id, client_order_id)` returns the existing `Order` snapshot instead of creating a duplicate order.
- **Frozen read-only models**: `Order`, `Trade`, and `Account` are frozen dataclasses. Callers can never mutate internal exchange state; any update produces a new copy.
- **Fill notifications**: Traders can receive fills via push callbacks (`subscribe_fills`) or by draining unread fill events (`poll_fills`).

## Planned Parts
- **Part 1.1 (Done)**: Package setup, domain exceptions (`errors.py`), and `Exchange` interface contract (`interface.py`).
- **Part 1.2 (Done)**: Frozen, validated data models (`models.py`): `Side`, `OrderStatus`, `Order`, `Trade`, `Account`.
- **Part 1.3 (Done)**: Single-stock `OrderBook` (`order_book.py`) with price-time priority, lazy cancellation, quantity reduction, and `BookDepth`.
- **Part 1.4 (Done)**: Account balance functions (`accounts.py`: reserve, release, settle) and `MatchingEngine` (`matching.py`) with price-time matching, price improvement refunds, and atomic self-trade rejection.
- **Part 1.5 (Current)**: Complete `Exchange` implementation (`interface.py`) coordinating accounts, `OrderBook`, `MatchingEngine`, `client_order_id` idempotency, lock serialization, and push/pull `Fill` notifications.

---

## Data Models (`exchange/models.py`)
All models are frozen dataclasses (`@dataclass(frozen=True)`) and raise domain exceptions from `exchange/errors.py` on invalid construction:

- **`Side`** (`StrEnum`): `Side.BUY`, `Side.SELL`.
- **`OrderStatus`** (`StrEnum`): `OrderStatus.OPEN`, `OrderStatus.PARTIALLY_FILLED`, `OrderStatus.FILLED`, `OrderStatus.CANCELLED`.
- **`Order`**: `order_id`, `client_order_id`, `trader_id`, `side`, `price_paise` (`> 0`), `quantity` (`> 0`), `remaining_quantity` (`0..quantity`), `status` (consistent with `remaining_quantity`), `sequence` (`>= 0`), plus derived `filled_quantity` (`quantity - remaining_quantity`).
- **`Trade`**: `trade_id`, `price_paise` (`> 0`), `quantity` (`> 0`), `buyer_id`, `seller_id` (must differ from `buyer_id`), `buy_order_id`, `sell_order_id` (must differ from `buy_order_id`), `sequence` (`>= 0`).
- **`Account`**: `trader_id`, `cash_paise` (`>= 0`), `reserved_cash_paise` (`0..cash_paise`), `shares` (`>= 0`), `reserved_shares` (`0..shares`), plus derived `available_cash_paise` and `available_shares`.
- **`Fill`**: `trade_id`, `order_id`, `client_order_id`, `trader_id`, `side`, `price_paise`, `quantity`, `remaining_quantity`, `sequence`, `role` (`"MAKER"` or `"TAKER"`).

---

## Exceptions (`exchange/errors.py`)
All exceptions inherit from `ExchangeError`:
- `InvalidOrderError`: Invalid order/query parameters, duplicate registration, invalid state transitions, or conflicting `client_order_id` reuse.
- `InsufficientCashError`: Trader does not have enough available cash (in paise) for a `BUY` order or has invalid/negative cash balances.
- `InsufficientSharesError`: Trader does not have enough available whole shares for a `SELL` order or has invalid/negative share balances.
- `UnknownTraderError`: Operation references a `trader_id` that has not been registered.
- `UnknownOrderError`: Operation references an `order_id` that does not exist.
- `SelfTradeError`: Incoming order or trade would match a trader against their own order.

---

## `Exchange` Contract (`exchange/interface.py`)

### `register_trader(trader_id: str, initial_cash_paise: int, initial_shares: int = 0) -> Account`
- **Inputs**:
  - `trader_id`: Non-empty unique string identifying the trader.
  - `initial_cash_paise`: Starting virtual cash in integer paise (`>= 0`).
  - `initial_shares`: Starting whole shares (`>= 0`, default `0`).
- **Return value**: Frozen `Account` snapshot (`trader_id`, `cash_paise`, `reserved_cash_paise`, `shares`, `reserved_shares`, plus derived `available_cash_paise` and `available_shares`).
- **Errors**: `InvalidOrderError` (invalid/duplicate `trader_id` or non-integer balances), `InsufficientCashError` / `InsufficientSharesError` (negative balances).

### `submit_limit_order(trader_id: str, side: Side, price_paise: int, quantity: int, client_order_id: str) -> Order`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `side`: `Side.BUY` or `Side.SELL`.
  - `price_paise`: Limit price in integer paise (`> 0`).
  - `quantity`: Whole-share quantity (`> 0`).
  - `client_order_id`: Non-empty string unique per trader for idempotent retries.
- **Return value**: Frozen `Order` snapshot (`order_id`, `client_order_id`, `trader_id`, `side`, `price_paise`, `quantity`, `remaining_quantity`, `status`, `sequence`, plus derived `filled_quantity`).
- **Errors**: `UnknownTraderError`, `InvalidOrderError`, `InsufficientCashError` (for `Side.BUY`), `InsufficientSharesError` (for `Side.SELL`), `SelfTradeError`.

### `cancel_order(trader_id: str, order_id: str) -> Order`
- **Inputs**:
  - `trader_id`: Registered trader ID requesting cancellation.
  - `order_id`: Exchange-assigned order ID.
- **Return value**: Frozen `Order` snapshot with `OrderStatus.CANCELLED`; any unfulfilled reserved cash or shares are released back to available balances.
- **Errors**: `UnknownTraderError`, `UnknownOrderError`, `InvalidOrderError` (order belongs to a different trader or is already filled/cancelled).

### `get_order(order_id: str) -> Order`
- **Inputs**:
  - `order_id`: Exchange-assigned order ID.
- **Return value**: Frozen `Order` snapshot.
- **Errors**: `UnknownOrderError`.

### `get_open_orders(trader_id: str) -> tuple[Order, ...]`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of frozen `Order` snapshots for all active (`OPEN` or `PARTIALLY_FILLED`) orders owned by `trader_id`.
- **Errors**: `UnknownTraderError`.

### `get_best_bid_ask() -> tuple[Optional[int], Optional[int]]`
- **Inputs**: None.
- **Return value**: `tuple[Optional[int], Optional[int]]` containing `(best_bid_paise, best_ask_paise)`. Each element is an integer price in paise, or `None` if that side of the order book is empty.
- **Errors**: None.

### `get_depth(levels: int = 5) -> BookDepth`
- **Inputs**:
  - `levels`: Positive integer specifying how many price levels per side to include (default `5`).
- **Return value**: Frozen `BookDepth(bids, asks)` named tuple containing `(price_paise, total_quantity)` pairs ordered from best price outward.
- **Errors**: `InvalidOrderError` (`levels <= 0` or non-integer).

### `get_account(trader_id: str) -> Account`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Frozen `Account` snapshot showing total, reserved, and derived available cash (`paise`) and whole shares.
- **Errors**: `UnknownTraderError`.

### `get_trades(limit: Optional[int] = None) -> tuple[Trade, ...]`
- **Inputs**:
  - `limit`: Optional positive integer limiting the result to the most recent `limit` trades.
- **Return value**: Immutable `tuple` of frozen `Trade` snapshots (`trade_id`, `price_paise`, `quantity`, `buyer_id`, `seller_id`, `buy_order_id`, `sell_order_id`, `sequence`).
- **Errors**: `InvalidOrderError` (`limit is not None` and `limit <= 0` or non-integer).

### `subscribe_fills(trader_id: str, callback: Callable[[Fill], None]) -> None`
- **Inputs**:
  - `trader_id`: Registered trader ID.
  - `callback`: Python callable invoked with a frozen `Fill` notification after the triggering order completes processing (outside the exchange lock; exceptions are caught so state stays intact).
- **Return value**: `None`.
- **Errors**: `UnknownTraderError`, `InvalidOrderError` (`callback` is not callable).

### `poll_fills(trader_id: str) -> tuple[Fill, ...]`
- **Inputs**:
  - `trader_id`: Registered trader ID.
- **Return value**: Immutable `tuple` of unread frozen `Fill` notifications in execution order, clearing the trader's unread queue.
- **Errors**: `UnknownTraderError`.
