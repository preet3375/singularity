"""Interactive terminal demo for ExchangeClient vs a live Exchange and human trader."""

from bots import (
    ExchangeClient,
    NoiseTrader,
    RandomWalkPriceSource,
    Simulation,
    TakerTrader,
)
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


def _print_snapshot(client: ExchangeClient) -> None:
    snap = client.snapshot(depth_levels=10)
    print(f"\n--- MarketSnapshot ({client.exchange.symbol}) ---")
    print(
        f"Best Bid: {snap.best_bid_paise if snap.best_bid_paise is not None else 'None'} paise | "
        f"Best Ask: {snap.best_ask_paise if snap.best_ask_paise is not None else 'None'} paise | "
        f"Mid: {snap.mid_price_paise if snap.mid_price_paise is not None else 'None'} | "
        f"Spread: {snap.spread_paise if snap.spread_paise is not None else 'None'} | "
        f"Last Trade: {snap.last_trade_price_paise if snap.last_trade_price_paise is not None else 'None'}"
    )
    print("Asks (lowest first):")
    if snap.depth.asks:
        for price, qty in snap.depth.asks:
            print(f"  {price:>8} paise : {qty} shares")
    else:
        print("  <empty>")
    print("Bids (highest first):")
    if snap.depth.bids:
        for price, qty in snap.depth.bids:
            print(f"  {price:>8} paise : {qty} shares")
    else:
        print("  <empty>")
    acct = snap.account
    print(
        f"\nBot Account ({acct.trader_id}): "
        f"cash={acct.cash_paise} (avail={acct.available_cash_paise}, res={acct.reserved_cash_paise}) | "
        f"shares={acct.shares} (avail={acct.available_shares}, res={acct.reserved_shares})"
    )
    print("Bot Open Orders:")
    if snap.open_orders:
        for o in snap.open_orders:
            print(
                f"  {o.order_id} ({o.client_order_id}): {o.side} "
                f"{o.remaining_quantity}/{o.quantity} @ {o.price_paise} paise [{o.status}]"
            )
    else:
        print("  <none>")


def _print_human_summary(ex: Exchange) -> None:
    acct = ex.get_account("human")
    open_orders = ex.get_open_orders("human")
    print(
        f"\nHuman Account: "
        f"cash={acct.cash_paise} (avail={acct.available_cash_paise}, res={acct.reserved_cash_paise}) | "
        f"shares={acct.shares} (avail={acct.available_shares}, res={acct.reserved_shares})"
    )
    print("Human Open Orders:")
    if open_orders:
        for o in open_orders:
            print(
                f"  {o.order_id} ({o.client_order_id}): {o.side} "
                f"{o.remaining_quantity}/{o.quantity} @ {o.price_paise} paise [{o.status}]"
            )
    else:
        print("  <none>")


def _print_fills(client: ExchangeClient) -> None:
    fills = client.drain_fills()
    print("\n--- Bot Fills Drained ---")
    if not fills:
        print("  <none>")
        return
    for f in fills:
        print(
            f"  {f.trade_id} (seq {f.sequence}): {f.role} {f.side} {f.quantity} @ "
            f"{f.price_paise} paise (order={f.order_id}, cid={f.client_order_id}, rem={f.remaining_quantity})"
        )


def _print_ascii_price_path(prices: list[int], width: int = 50, height: int = 10) -> None:
    if not prices:
        print("  <no steps>")
        return
    if len(prices) > width:
        indices = [int(i * (len(prices) - 1) / (width - 1)) for i in range(width)]
        sampled = [prices[idx] for idx in indices]
    else:
        sampled = list(prices)

    lo = min(sampled)
    hi = max(sampled)
    span = hi - lo
    grid = [[" " for _ in range(len(sampled))] for _ in range(height)]
    for col, price in enumerate(sampled):
        row = height // 2 if span == 0 else (height - 1) - int(round((price - lo) * (height - 1) / span))
        grid[row][col] = "*"

    print(f"\n--- ASCII Fair Price Path (min={lo}, max={hi} paise, samples={len(sampled)}/{len(prices)}) ---")
    for r_idx, row_chars in enumerate(grid):
        label = f"{hi:>7}" if r_idx == 0 else (f"{lo:>7}" if r_idx == height - 1 else "       ")
        print(f"{label} | {''.join(row_chars)}")
    print(f"        +-{'-' * len(sampled)}")


def _run_simulation_menu() -> None:
    seed = _parse_number(input("Master seed (e.g. 42): "))
    steps = _parse_number(input("Number of steps (e.g. 200): "))
    num_noise = _parse_number(input("Number of NoiseTraders (e.g. 4): "))
    num_takers = _parse_number(input("Number of TakerTraders (e.g. 2): "))

    for name, val, low in (
        ("seed", seed, 0),
        ("steps", steps, 0),
        ("noise traders", num_noise, 0),
        ("taker traders", num_takers, 0),
    ):
        if not isinstance(val, int) or isinstance(val, bool) or val < low:
            print(f"\nError: {name} must be an integer >= {low} (got {val!r}).")
            return

    sim_ex = Exchange()
    ps = RandomWalkPriceSource(start_price_paise=10_000, step_std_paise=40.0)
    traders: list[NoiseTrader | TakerTrader] = [
        NoiseTrader(sim_ex, f"noise_{i}") for i in range(num_noise)
    ] + [TakerTrader(sim_ex, f"taker_{i}") for i in range(num_takers)]

    df = Simulation(sim_ex, ps, traders, seed=seed, steps=steps).run()
    total_trades = int(df["cumulative_trades"].iloc[-1]) if len(df) else 0
    total_rejected = int(df["rejected_orders"].sum()) if len(df) else 0
    best_bid, best_ask = sim_ex.get_best_bid_ask()

    print("\n=== Simulation Summary ===")
    print(f"Seed: {seed} | Steps: {steps} | NoiseTraders: {num_noise} | TakerTraders: {num_takers}")
    print(f"Total Trades: {total_trades} | Total Rejected Orders: {total_rejected}")
    print(f"Final Best Bid: {best_bid} | Final Best Ask: {best_ask}")
    if len(df):
        print(
            f"Fair Price: start={int(df['fair_price'].iloc[0])}, "
            f"end={int(df['fair_price'].iloc[-1])}, "
            f"min={int(df['fair_price'].min())}, max={int(df['fair_price'].max())}"
        )
        print("\nLast 5 steps:")
        print(df.tail(5).to_string(index=False))
        _print_ascii_price_path([int(p) for p in df["fair_price"].tolist()])
    else:
        print("No steps executed (0 rows).")


def main() -> None:
    ex = Exchange()
    client = ExchangeClient(ex, "bot")
    client.register(cash_paise=200_000, shares=20)
    ex.register_trader("human", initial_cash_paise=200_000, initial_shares=20)
    human_cid = 0

    print(f"Singularity Bot ExchangeClient Demo ({ex.symbol})")
    print("Registered 'bot' (200000 paise, 20 shares) and 'human' (200000 paise, 20 shares).")

    while True:
        print("\nMenu:")
        print("  1) Bot: Place BID (buy)")
        print("  2) Bot: Place ASK (sell)")
        print("  3) Bot: Cancel order")
        print("  4) Bot: Cancel ALL open orders")
        print("  5) Bot: View MarketSnapshot")
        print("  6) Bot: Drain fills")
        print("  7) Bot: Resync open orders")
        print("  8) Human: Place BUY / SELL order")
        print("  9) Human: Cancel order")
        print(" 10) Human: View account & open orders")
        print(" 11) Run simulation")
        print(" 12) Exit")
        choice = input("Choose [1-12]: ").strip()

        if choice == "12":
            print("Goodbye.")
            break
        if choice not in {str(i) for i in range(1, 12)}:
            print("Invalid choice. Enter 1-12.")
            continue

        if choice in {"1", "2"}:
            price = _parse_number(input("Limit price in paise (e.g. 10000): "))
            qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))
            res = (
                client.place_bid(price, qty)  # type: ignore[arg-type]
                if choice == "1"
                else client.place_ask(price, qty)  # type: ignore[arg-type]
            )
            if res.ok and res.order is not None:
                o = res.order
                print(
                    f"\nOrderResult: ok=True | {o.order_id} ({o.client_order_id}) "
                    f"{o.side} {o.quantity} @ {o.price_paise} -> status={o.status}, rem={o.remaining_quantity}"
                )
            else:
                print(f"\nOrderResult: ok=False | error={res.error}")
            _print_snapshot(client)

        elif choice == "3":
            oid = input("Bot Order ID (e.g. ord-1): ").strip()
            res = client.cancel(oid)
            print(
                f"\nCancelResult: ok={res.ok} | order_id={res.order_id} | "
                f"cancelled_count={res.cancelled_count} | error={res.error}"
            )
            _print_snapshot(client)

        elif choice == "4":
            res = client.cancel_all()
            print(
                f"\nCancelAllResult: ok={res.ok} | attempted={res.attempted_count} | "
                f"cancelled={res.cancelled_count} | already_closed={res.already_closed_count} | "
                f"failed={res.failed_count}"
            )
            _print_snapshot(client)

        elif choice == "5":
            _print_snapshot(client)

        elif choice == "6":
            _print_fills(client)

        elif choice == "7":
            synced = client.resync()
            print(f"\nResynced {len(synced)} open order(s) for 'bot'.")
            _print_snapshot(client)

        elif choice == "8":
            side_raw = input("Side (BUY or SELL): ").strip().upper()
            if side_raw not in {"BUY", "SELL"}:
                print("\nError: Side must be BUY or SELL.")
                continue
            side = Side.BUY if side_raw == "BUY" else Side.SELL
            price = _parse_number(input("Limit price in paise (e.g. 10000): "))
            qty = _parse_number(input("Quantity in whole shares (e.g. 5): "))
            human_cid += 1
            try:
                order = ex.submit_limit_order(
                    "human",
                    side,
                    price,  # type: ignore[arg-type]
                    qty,  # type: ignore[arg-type]
                    f"human-{human_cid}",
                )
                print(
                    f"\nHuman Order: {order.order_id} ({order.client_order_id}) "
                    f"{order.side} {order.quantity} @ {order.price_paise} -> "
                    f"status={order.status}, rem={order.remaining_quantity}"
                )
                _print_human_summary(ex)
            except ExchangeError as exc:
                print(f"\nHuman Error [{type(exc).__name__}]: {exc}")

        elif choice == "9":
            oid = input("Human Order ID (e.g. ord-2): ").strip()
            try:
                cancelled = ex.cancel_order("human", oid)
                print(
                    f"\nHuman Cancelled: {cancelled.order_id} "
                    f"({cancelled.remaining_quantity} remaining @ {cancelled.price_paise})"
                )
                _print_human_summary(ex)
            except ExchangeError as exc:
                print(f"\nHuman Error [{type(exc).__name__}]: {exc}")

        elif choice == "10":
            _print_human_summary(ex)

        elif choice == "11":
            _run_simulation_menu()


if __name__ == "__main__":
    main()
