"""Interactive terminal demo for Phase 1, Part 1.3 limit order book.

Lets you add buy/sell orders with your own price and quantity, cancel an order
by ID, inspect the order book depth and best bid/ask, or validate an Account.
Note: orders rest in the book and do not match yet in Part 1.3.
"""

from exchange.errors import ExchangeError
from exchange.models import Account, Order, OrderStatus, Side
from exchange.order_book import OrderBook


def _parse_number(raw: str) -> object:
    """Convert numeric text to int, float, or bool so validation catches bad types."""
    text = raw.strip()
    if text.lower() in {"true", "false"}:
        return text.lower() == "true"
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return text


def _print_book(book: OrderBook) -> None:
    best_bid, best_ask = book.best_bid_ask()
    depth = book.get_depth(levels=10)

    print("\n--- Order Book (no matching yet) ---")
    print(f"Best Bid: {best_bid if best_bid is not None else 'None'} paise")
    print(f"Best Ask: {best_ask if best_ask is not None else 'None'} paise")
    if best_bid is not None and best_ask is not None and best_bid >= best_ask:
        print("(Note: bid >= ask, but matching is not built until Part 1.4.)")

    print("Asks (lowest first):")
    if depth.asks:
        for price, qty in depth.asks:
            print(f"  {price:>8} paise : {qty} shares")
    else:
        print("  <empty>")

    print("Bids (highest first):")
    if depth.bids:
        for price, qty in depth.bids:
            print(f"  {price:>8} paise : {qty} shares")
    else:
        print("  <empty>")


def _add_order(book: OrderBook, side: Side, seq: int) -> bool:
    trader_id = input("Trader ID (e.g. bot_1) [bot_1]: ").strip() or "bot_1"
    price = _parse_number(input("Limit price in paise (e.g. 10500): "))
    qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))
    order_id = f"ord-{seq}"

    order = Order(
        order_id=order_id,
        client_order_id=f"cid-{seq}",
        trader_id=trader_id,
        side=side,
        price_paise=price,  # type: ignore[arg-type]
        quantity=qty,  # type: ignore[arg-type]
        remaining_quantity=qty,  # type: ignore[arg-type]
        status=OrderStatus.OPEN,
        sequence=seq,
    )
    book.add_order(order)
    print(
        f"\nAdded {order.side} order {order.order_id}: "
        f"{order.quantity} shares @ {order.price_paise} paise (seq {order.sequence})"
    )
    _print_book(book)
    return True


def _cancel_order(book: OrderBook) -> None:
    order_id = input("Order ID to cancel (e.g. ord-1): ").strip()
    cancelled = book.cancel_order(order_id)
    print(
        f"\nCancelled {cancelled.order_id} ({cancelled.side} @ {cancelled.price_paise} paise)"
    )
    _print_book(book)


def _create_account() -> None:
    trader_id = input("Trader ID (e.g. bot_1): ")
    cash = _parse_number(input("Total cash in paise (e.g. 100000): "))
    reserved_cash = _parse_number(input("Reserved cash in paise (e.g. 0): "))
    shares = _parse_number(input("Total whole shares (e.g. 10): "))
    reserved_shares = _parse_number(input("Reserved whole shares (e.g. 0): "))

    account = Account(
        trader_id=trader_id,
        cash_paise=cash,  # type: ignore[arg-type]
        reserved_cash_paise=reserved_cash,  # type: ignore[arg-type]
        shares=shares,  # type: ignore[arg-type]
        reserved_shares=reserved_shares,  # type: ignore[arg-type]
    )
    print("\nAccount created (frozen):")
    print(f"  Trader:          {account.trader_id}")
    print(
        f"  Cash (paise):    {account.cash_paise} "
        f"(reserved: {account.reserved_cash_paise}, available: {account.available_cash_paise})"
    )
    print(
        f"  Shares:          {account.shares} "
        f"(reserved: {account.reserved_shares}, available: {account.available_shares})"
    )


def main() -> None:
    print("Singularity Order Book Demo (Part 1.3 — orders do not match yet)")
    book = OrderBook()
    seq = 1

    while True:
        print("\nMenu:")
        print("  1) Add BUY order")
        print("  2) Add SELL order")
        print("  3) Cancel order by ID")
        print("  4) Show order book & best bid/ask")
        print("  5) Create/validate Account")
        print("  6) Exit")
        choice = input("Choose [1-6]: ").strip()

        if choice == "6":
            print("Goodbye.")
            break
        if choice not in {"1", "2", "3", "4", "5"}:
            print("Invalid choice. Enter 1-6.")
            continue

        try:
            if choice == "1" and _add_order(book, Side.BUY, seq):
                seq += 1
            elif choice == "2" and _add_order(book, Side.SELL, seq):
                seq += 1
            elif choice == "3":
                _cancel_order(book)
            elif choice == "4":
                _print_book(book)
            elif choice == "5":
                _create_account()
        except ExchangeError as exc:
            print(f"\nError [{type(exc).__name__}]: {exc}")


if __name__ == "__main__":
    main()
