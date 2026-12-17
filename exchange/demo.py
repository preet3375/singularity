"""Interactive terminal demo using only the public Exchange interface.

Lets you register traders, submit BUY/SELL limit orders, cancel orders,
and inspect the order book, balances, open orders, and executed trades.
"""

from exchange import Exchange, ExchangeError, Side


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


def _print_book(ex: Exchange) -> None:
    best_bid, best_ask = ex.get_best_bid_ask()
    depth = ex.get_depth(levels=10)
    print(f"\n--- Order Book ({ex.symbol}) ---")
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


def _print_trader_summary(ex: Exchange, trader_id: str) -> None:
    acct = ex.get_account(trader_id)
    open_orders = ex.get_open_orders(trader_id)
    print(f"\n--- Account: {acct.trader_id} ---")
    print(
        f"Cash:   {acct.cash_paise} paise "
        f"(available={acct.available_cash_paise}, reserved={acct.reserved_cash_paise})"
    )
    print(
        f"Shares: {acct.shares} "
        f"(available={acct.available_shares}, reserved={acct.reserved_shares})"
    )
    print("Open orders:")
    if open_orders:
        for o in open_orders:
            print(
                f"  {o.order_id} ({o.client_order_id}): {o.side} "
                f"{o.remaining_quantity}/{o.quantity} @ {o.price_paise} paise [{o.status}]"
            )
    else:
        print("  <none>")


def _print_trades(ex: Exchange, limit: int = 10) -> None:
    trades = ex.get_trades(limit=limit)
    print(f"\n--- Trades (up to last {limit}) ---")
    if not trades:
        print("  <none>")
        return
    for t in trades:
        print(
            f"  {t.trade_id} (seq {t.sequence}): {t.quantity} shares @ {t.price_paise} paise "
            f"| buyer={t.buyer_id} ({t.buy_order_id}), seller={t.seller_id} ({t.sell_order_id})"
        )


def _register_trader(ex: Exchange) -> None:
    trader_id = input("Trader ID (e.g. alice): ").strip()
    cash = _parse_number(input("Starting cash in paise (e.g. 100000): "))
    shares = _parse_number(input("Starting whole shares (e.g. 10): "))
    acct = ex.register_trader(trader_id, cash, shares)  # type: ignore[arg-type]
    ex.subscribe_fills(
        acct.trader_id,
        lambda f: print(
            f"  [FILL NOTICE -> {f.trader_id}] {f.role} {f.side} {f.quantity} @ "
            f"{f.price_paise} paise (order={f.order_id}, rem={f.remaining_quantity})"
        ),
    )
    print(
        f"\nRegistered {acct.trader_id}: {acct.cash_paise} paise, {acct.shares} shares."
    )


def _submit_order(ex: Exchange, side: Side, next_cid: int) -> bool:
    trader_id = input("Trader ID: ").strip()
    price = _parse_number(input("Limit price in paise (e.g. 10500): "))
    qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))
    cid_raw = input(f"Client order ID [cid-{next_cid}]: ").strip()
    client_order_id = cid_raw or f"cid-{next_cid}"

    order = ex.submit_limit_order(
        trader_id=trader_id,
        side=side,
        price_paise=price,  # type: ignore[arg-type]
        quantity=qty,  # type: ignore[arg-type]
        client_order_id=client_order_id,
    )
    print(
        f"\nOrder result: {order.order_id} ({order.client_order_id}) "
        f"{order.side} {order.quantity} @ {order.price_paise} paise -> "
        f"status={order.status}, remaining={order.remaining_quantity}"
    )
    _print_book(ex)
    _print_trader_summary(ex, trader_id)
    return cid_raw == ""


def _cancel_order(ex: Exchange) -> None:
    trader_id = input("Trader ID: ").strip()
    order_id = input("Order ID (e.g. ord-1): ").strip()
    cancelled = ex.cancel_order(trader_id, order_id)
    print(
        f"\nCancelled {cancelled.order_id} ({cancelled.side} "
        f"{cancelled.remaining_quantity} remaining @ {cancelled.price_paise} paise)"
    )
    _print_book(ex)
    _print_trader_summary(ex, trader_id)


def main() -> None:
    ex = Exchange()
    print(f"Singularity Exchange Demo ({ex.symbol}) — Public Interface")
    next_cid = 1

    while True:
        print("\nMenu:")
        print("  1) Register trader")
        print("  2) Place BUY limit order")
        print("  3) Place SELL limit order")
        print("  4) Cancel order")
        print("  5) View order book & best bid/ask")
        print("  6) View trader balances & open orders")
        print("  7) View trades")
        print("  8) Exit")
        choice = input("Choose [1-8]: ").strip()

        if choice == "8":
            print("Goodbye.")
            break
        if choice not in {"1", "2", "3", "4", "5", "6", "7"}:
            print("Invalid choice. Enter 1-8.")
            continue

        try:
            if choice == "1":
                _register_trader(ex)
            elif choice == "2" and _submit_order(ex, Side.BUY, next_cid):
                next_cid += 1
            elif choice == "3" and _submit_order(ex, Side.SELL, next_cid):
                next_cid += 1
            elif choice == "4":
                _cancel_order(ex)
            elif choice == "5":
                _print_book(ex)
            elif choice == "6":
                tid = input("Trader ID: ").strip()
                _print_trader_summary(ex, tid)
            elif choice == "7":
                _print_trades(ex)
        except ExchangeError as exc:
            print(f"\nError [{type(exc).__name__}]: {exc}")


if __name__ == "__main__":
    main()
