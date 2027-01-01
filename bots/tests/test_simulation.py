"""Tests for PriceSource, NoiseTrader, TakerTrader, and Simulation."""

import pandas as pd
import pytest

from bots import (
    NoiseTrader,
    NoiseTraderConfig,
    PriceSource,
    RandomWalkPriceSource,
    SIMULATION_COLUMNS,
    Simulation,
    TakerTrader,
    TakerTraderConfig,
)
from exchange import Exchange


def _build_default_traders(
    ex: Exchange, num_noise: int = 4, num_takers: int = 2
) -> list[NoiseTrader | TakerTrader]:
    traders: list[NoiseTrader | TakerTrader] = []
    for i in range(num_noise):
        traders.append(NoiseTrader(ex, f"noise_{i}"))
    for i in range(num_takers):
        traders.append(TakerTrader(ex, f"taker_{i}"))
    return traders


def test_random_walk_price_source_always_positive_integers() -> None:
    ps = RandomWalkPriceSource(
        start_price_paise=50,
        step_std_paise=200.0,
        drift_paise=-100.0,
        seed=7,
    )
    assert isinstance(ps, PriceSource)
    assert ps.current_price == 50

    prices = [ps.next_price(step) for step in range(100)]
    assert all(isinstance(p, int) and not isinstance(p, bool) and p >= 1 for p in prices)
    assert min(prices) == 1

    with pytest.raises(ValueError):
        RandomWalkPriceSource(start_price_paise=0)
    with pytest.raises(ValueError):
        RandomWalkPriceSource(start_price_paise=100, step_std_paise=-1.0)
    with pytest.raises(ValueError):
        ps.next_price(-1)


def test_simulation_determinism_same_seed_and_different_seed() -> None:
    def run_once(seed: int) -> tuple[pd.DataFrame, Exchange]:
        ex = Exchange()
        ps = RandomWalkPriceSource(start_price_paise=10_000, step_std_paise=40.0)
        traders = _build_default_traders(ex, num_noise=3, num_takers=2)
        sim = Simulation(ex, ps, traders, seed=seed, steps=150)
        df = sim.run()
        return df, ex

    df_a1, ex_a1 = run_once(42)
    df_a2, ex_a2 = run_once(42)
    df_b, _ex_b = run_once(99)

    assert list(df_a1.columns) == SIMULATION_COLUMNS
    pd.testing.assert_frame_equal(df_a1, df_a2)
    assert ex_a1.get_trades() == ex_a2.get_trades()
    assert not df_a1.equals(df_b)


def test_liquidity_seeding_and_zero_traders_and_hook() -> None:
    ex = Exchange()
    ps = RandomWalkPriceSource(start_price_paise=10_000, step_std_paise=25.0)
    hook_calls: list[tuple[int, int]] = []

    sim = Simulation(
        ex,
        ps,
        traders=[],
        seed=12,
        steps=5,
        ladder_levels=4,
        ladder_step_paise=50,
        ladder_qty=8,
        on_step=lambda step, price: hook_calls.append((step, price)),
    )
    df = sim.run()

    assert len(df) == 5
    assert len(hook_calls) == 5
    assert hook_calls == [(row["step"], row["fair_price"]) for _, row in df.iterrows()]
    assert ex.get_best_bid_ask() == (9_950, 10_050)
    depth = ex.get_depth(levels=10)
    assert len(depth.bids) == 4
    assert len(depth.asks) == 4
    assert (df["trades_this_step"] == 0).all()
    assert (df["rejected_orders"] == 0).all()

    # Zero steps still seeds liquidity and returns empty DataFrame with expected columns
    ex_zero = Exchange()
    df_zero = Simulation(
        ex_zero,
        RandomWalkPriceSource(start_price_paise=10_000),
        traders=[],
        seed=1,
        steps=0,
    ).run()
    assert list(df_zero.columns) == SIMULATION_COLUMNS
    assert len(df_zero) == 0
    assert ex_zero.get_best_bid_ask() == (9_950, 10_050)


def test_rejected_orders_counted_not_raised_and_never_overspend() -> None:
    ex = Exchange()
    ps = RandomWalkPriceSource(start_price_paise=10_000, step_std_paise=0.0)
    # Tight cash & shares force InsufficientCashError / InsufficientSharesError / SelfTradeError
    poor_noise = NoiseTrader(
        ex,
        "poor_noise",
        NoiseTraderConfig(
            initial_cash_paise=5_000,
            initial_shares=1,
            order_prob=1.0,
            cancel_prob=0.0,
            min_qty=2,
            max_qty=3,
        ),
    )
    poor_taker = TakerTrader(
        ex,
        "poor_taker",
        TakerTraderConfig(
            initial_cash_paise=1_000,
            initial_shares=0,
            trade_prob=1.0,
            min_qty=2,
            max_qty=2,
        ),
    )

    sim = Simulation(ex, ps, [poor_noise, poor_taker], seed=5, steps=20)
    df = sim.run()

    assert poor_noise.rejected_count > 0
    assert poor_taker.rejected_count > 0
    assert int(df["rejected_orders"].sum()) == poor_noise.rejected_count + poor_taker.rejected_count

    for tid in ("poor_noise", "poor_taker", sim.seeder_id):
        acct = ex.get_account(tid)
        assert acct.cash_paise >= 0
        assert acct.reserved_cash_paise >= 0
        assert acct.available_cash_paise >= 0
        assert acct.shares >= 0
        assert acct.reserved_shares >= 0
        assert acct.available_shares >= 0


def test_five_thousand_steps_invariants_and_conservation() -> None:
    ex = Exchange()
    ps = RandomWalkPriceSource(start_price_paise=10_000, step_std_paise=35.0)
    noise_cfg = NoiseTraderConfig(initial_cash_paise=400_000, initial_shares=80)
    taker_cfg = TakerTraderConfig(initial_cash_paise=400_000, initial_shares=80)

    traders: list[NoiseTrader | TakerTrader] = [
        NoiseTrader(ex, f"noise_{i}", noise_cfg) for i in range(3)
    ] + [TakerTrader(ex, f"taker_{i}", taker_cfg) for i in range(2)]

    seeder_cash = 10_000_000
    seeder_shares = 2_000
    expected_total_cash = seeder_cash + 3 * noise_cfg.initial_cash_paise + 2 * taker_cfg.initial_cash_paise
    expected_total_shares = seeder_shares + 3 * noise_cfg.initial_shares + 2 * taker_cfg.initial_shares

    sim = Simulation(
        ex,
        ps,
        traders,
        seed=2027,
        steps=5_000,
        seeder_cash_paise=seeder_cash,
        seeder_shares=seeder_shares,
    )
    df = sim.run()

    assert len(df) == 5_000
    assert list(df.columns) == SIMULATION_COLUMNS
    assert int(df["cumulative_trades"].iloc[-1]) == len(ex.get_trades())
    assert int(df["trades_this_step"].sum()) == len(ex.get_trades())
    assert int(df["cumulative_trades"].iloc[-1]) > 0

    all_ids = [sim.seeder_id] + [t.trader_id for t in traders]
    accounts = [ex.get_account(tid) for tid in all_ids]
    assert sum(a.cash_paise for a in accounts) == expected_total_cash
    assert sum(a.shares for a in accounts) == expected_total_shares
    for acct in accounts:
        assert acct.cash_paise >= 0
        assert acct.available_cash_paise >= 0
        assert acct.shares >= 0
        assert acct.available_shares >= 0
