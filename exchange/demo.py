"""Interactive terminal demo for Phase 1, Part 1.4 matching and settlement.

Lets you configure two or more traders with starting cash and shares, submit
BUY/SELL limit orders, cancel orders, and inspect trades, book depth, and
balances after every action.
"""

from exchange.accounts import release_for_order, reserve_for_order
from exchange.errors import ExchangeError, UnknownTraderError
from exchange.matching import MatchingEngine
from exchange.models import Account, Order, OrderStatus, Side, Trade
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


def _print_state(
    book: OrderBook,
    accounts: dict[str, Account],
    trades: list[Trade],
) -> None:
    best_bid, best_ask = book.best_bid_ask()
    depth = book.get_depth(levels=10)

    print("\n--- Order Book ---")
    print(
        f"Best Bid: {best_bid if best_bid is not None else 'None'} paise | "
        f"Best Ask: {best_ask if best_ask is not None else 'None'} paise"
    )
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

    print("\n--- Trader Balances ---")
    for acct in accounts.values():
        print(
            f"  {acct.trader_id:<10} | "
            f"cash={acct.cash_paise} (avail={acct.available_cash_paise}, res={acct.reserved_cash_paise}) | "
            f"shares={acct.shares} (avail={acct.available_shares}, res={acct.reserved_shares})"
        )

    if trades:
        print("\n--- Recent Trades (last 5) ---")
        for t in trades[-5:]:
            print(
                f"  {t.trade_id}: {t.quantity} shares @ {t.price_paise} paise "
                f"({t.buyer_id} bought from {t.seller_id})"
            )


def _register_trader(accounts: dict[str, Account], default_name: str = "") -> None:
    prompt = (
        f"Trader ID [{default_name}]: " if default_name else "Trader ID (e.g. carol): "
    )
    trader_id = input(prompt).strip() or default_name
    if trader_id in accounts:
        print(f"Trader {trader_id!r} already exists.")
        return

    cash = _parse_number(input(f"Starting cash in paise for {trader_id} (e.g. 100000): "))
    shares = _parse_number(input(f"Starting whole shares for {trader_id} (e.g. 10): "))
    acct = Account(
        trader_id=trader_id,
        cash_paise=cash,  # type: ignore[arg-type]
        shares=shares,  # type: ignore[arg-type]
    )
    accounts[trader_id] = acct
    print(f"Registered {acct.trader_id}: {acct.cash_paise} paise, {acct.shares} shares.")


def _place_order(
    book: OrderBook,
    engine: MatchingEngine,
    accounts: dict[str, Account],
    all_trades: list[Trade],
    side: Side,
    seq: int,
) -> bool:
    trader_id = input("Trader ID: ").strip()
    if trader_id not in accounts:
        raise UnknownTraderError(f"Unknown trader_id: {trader_id!r}")

    price = _parse_number(input("Limit price in paise (e.g. 10500): "))
    qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))

    prev_account = accounts[trader_id]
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

    accounts[trader_id] = reserve_for_order(prev_account, side, order.price_paise, order.quantity)
    try:
        result = engine.match(order, accounts)
    except ExchangeError:
        accounts[trader_id] = prev_account
        raise

    all_trades.extend(result.trades)
    print(
        f"\nOrder {result.order.order_id} ({result.order.side} {result.order.quantity} @ "
        f"{result.order.price_paise} paise) -> status={result.order.status}, "
        f"remaining={result.order.remaining_quantity}, trades={len(result.trades)}"
    )
    for t in result.trades:
        print(
            f"  TRADE {t.trade_id}: {t.quantity} shares @ {t.price_paise} paise "
            f"(buyer={t.buyer_id}, seller={t.seller_id})"
        )
    _print_state(book, accounts, all_trades)
    return True


def _cancel_order(
    book: OrderBook,
    accounts: dict[str, Account],
    all_trades: list[Trade],
) -> None:
    order_id = input("Order ID to cancel (e.g. ord-1): ").strip()
    cancelled = book.cancel_order(order_id)
    accounts[cancelled.trader_id] = release_for_order(
        accounts[cancelled.trader_id], cancelled
    )
    print(f"\nCancelled {cancelled.order_id} for {cancelled.trader_id}.")
    _print_state(book, accounts, all_trades)


def main() -> None:
    print("Singularity Matching & Settlement Demo (Part 1.4)")
    book = OrderBook()
    engine = MatchingEngine(book)
    accounts: dict[str, Account] = {}
    all_trades: list[Trade] = []

    print("\nSet up at least two traders first:")
    for default_name in ("alice", "bob"):
        while default_name not in accounts:
            try:
                _register_trader(accounts, default_name=default_name)
            except ExchangeError as exc:
                print(f"Error [{type(exc).__name__}]: {exc}")

    seq = 1
    while True:
        print("\nMenu:")
        print("  1) Place BUY order")
        print("  2) Place SELL order")
        print("  3) Cancel order by ID")
        print("  4) Add another trader")
        print("  5) Show book, balances & trades")
        print("  6) Exit")
        choice = input("Choose [1-6]: ").strip()

        if choice == "6":
            print("Goodbye.")
            break
        if choice not in {"1", "2", "3", "4", "5"}:
            print("Invalid choice. Enter 1-6.")
            continue

        try:
            if choice == "1" and _place_order(
                book, engine, accounts, all_trades, Side.BUY, seq
            ):
                seq += 1
            elif choice == "2" and _place_order(
                book, engine, accounts, all_trades, Side.SELL, seq
            ):
                seq += 1
            elif choice == "3":
                _cancel_order(book, accounts, all_trades)
            elif choice == "4":
                _register_trader(accounts)
            elif choice == "5":
                _print_state(book, accounts, all_trades)
        except ExchangeError as exc:
            print(f"\nError [{type(exc).__name__}]: {exc}")


if __name__ == "__main__":
    main()
