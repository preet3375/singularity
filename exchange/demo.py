"""Interactive terminal demo for Phase 1, Part 1.2 data models.

Lets you enter values to build frozen Account and Order models and see either
the formatted snapshot or a readable validation error.
"""

from exchange.errors import ExchangeError
from exchange.models import Account, Order, OrderStatus, Side


def _parse_number(raw: str) -> object:
    """Convert numeric text to int or float so model validation catches floats."""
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
    print(f"  Cash (paise):    {account.cash_paise} (reserved: {account.reserved_cash_paise}, available: {account.available_cash_paise})")
    print(f"  Shares:          {account.shares} (reserved: {account.reserved_shares}, available: {account.available_shares})")


def _create_order(next_seq: int) -> bool:
    trader_id = input("Trader ID (e.g. bot_1): ")
    raw_side = input("Side (BUY or SELL): ").strip().upper()
    price = _parse_number(input("Limit price in paise (e.g. 10500): "))
    qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))
    client_order_id = input("Client order ID (e.g. cid-1): ")

    try:
        side: object = Side(raw_side)
    except ValueError:
        side = raw_side

    order = Order(
        order_id=f"ord-{next_seq}",
        client_order_id=client_order_id,
        trader_id=trader_id,
        side=side,  # type: ignore[arg-type]
        price_paise=price,  # type: ignore[arg-type]
        quantity=qty,  # type: ignore[arg-type]
        remaining_quantity=qty,  # type: ignore[arg-type]
        status=OrderStatus.OPEN,
        sequence=next_seq,
    )
    print("\nOrder created (frozen):")
    print(f"  Order ID:   {order.order_id} (client: {order.client_order_id})")
    print(f"  Trader:     {order.trader_id}")
    print(f"  Side:       {order.side}")
    print(f"  Price:      {order.price_paise} paise")
    print(f"  Quantity:   {order.quantity} (remaining: {order.remaining_quantity}, filled: {order.filled_quantity})")
    print(f"  Status:     {order.status} (seq: {order.sequence})")
    return True


def main() -> None:
    print("Singularity Data Models Demo (Part 1.2)")
    seq = 1
    while True:
        print("\nMenu:")
        print("  1) Create Account")
        print("  2) Create Order")
        print("  3) Exit")
        choice = input("Choose [1-3]: ").strip()

        if choice == "3":
            print("Goodbye.")
            break
        if choice not in {"1", "2"}:
            print("Invalid choice. Enter 1, 2, or 3.")
            continue

        try:
            if choice == "1":
                _create_account()
            elif choice == "2" and _create_order(seq):
                seq += 1
        except ExchangeError as exc:
            print(f"\nError [{type(exc).__name__}]: {exc}")


if __name__ == "__main__":
    main()
