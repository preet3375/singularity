"""Unit tests for Phase 1, Part 1.4 immutable account balance operations."""

import pytest

from exchange import (
    Account,
    InsufficientCashError,
    InsufficientSharesError,
    InvalidOrderError,
    Order,
    OrderStatus,
    SelfTradeError,
    Side,
    release_cash,
    release_for_order,
    release_shares,
    reserve_cash,
    reserve_for_order,
    reserve_shares,
    settle_trade,
)


def test_reserve_and_release_cash_and_shares() -> None:
    acct = Account(trader_id="alice", cash_paise=100_000, shares=20)

    r_cash = reserve_cash(acct, 40_000)
    assert acct.reserved_cash_paise == 0
    assert r_cash.reserved_cash_paise == 40_000
    assert r_cash.available_cash_paise == 60_000

    r_both = reserve_shares(r_cash, 8)
    assert r_both.reserved_shares == 8
    assert r_both.available_shares == 12

    rel_cash = release_cash(r_both, 15_000)
    assert rel_cash.reserved_cash_paise == 25_000
    assert rel_cash.available_cash_paise == 75_000

    rel_shares = release_shares(rel_cash, 3)
    assert rel_shares.reserved_shares == 5
    assert rel_shares.available_shares == 15

    # Zero release is a safe no-op
    assert release_cash(rel_shares, 0) == rel_shares
    assert release_shares(rel_shares, 0) == rel_shares


def test_reserve_and_release_for_order() -> None:
    acct = Account(trader_id="alice", cash_paise=100_000, shares=15)
    after_buy_res = reserve_for_order(acct, Side.BUY, 10_000, 4)
    assert after_buy_res.reserved_cash_paise == 40_000
    assert after_buy_res.available_cash_paise == 60_000

    buy_order = Order(
        order_id="o1",
        client_order_id="c1",
        trader_id="alice",
        side=Side.BUY,
        price_paise=10_000,
        quantity=4,
        remaining_quantity=3,
        status=OrderStatus.PARTIALLY_FILLED,
        sequence=1,
    )
    # Only remaining_quantity (3 * 10_000 = 30_000) is released on cancel
    released_buy = release_for_order(after_buy_res, buy_order)
    assert released_buy.reserved_cash_paise == 10_000

    after_sell_res = reserve_for_order(acct, Side.SELL, 10_500, 6)
    assert after_sell_res.reserved_shares == 6
    assert after_sell_res.available_shares == 9


def test_reserve_and_release_errors() -> None:
    acct = Account(trader_id="alice", cash_paise=10_000, reserved_cash_paise=4_000, shares=5, reserved_shares=2)

    with pytest.raises(InsufficientCashError):
        reserve_cash(acct, 6_001)
    with pytest.raises(InsufficientSharesError):
        reserve_shares(acct, 4)
    with pytest.raises(InsufficientCashError):
        release_cash(acct, 4_001)
    with pytest.raises(InsufficientSharesError):
        release_shares(acct, 3)

    with pytest.raises(InvalidOrderError):
        reserve_cash(acct, 0)
    with pytest.raises(InvalidOrderError):
        reserve_shares(acct, True)  # type: ignore[arg-type]
    with pytest.raises(InvalidOrderError):
        release_cash(acct, -1)


def test_settle_trade_with_price_improvement() -> None:
    # Buyer reserved 4 shares at limit 10_500 (= 42_000), trades at 10_000 (= 40_000)
    buyer = Account(
        trader_id="alice",
        cash_paise=100_000,
        reserved_cash_paise=42_000,
        shares=0,
    )
    seller = Account(
        trader_id="bob",
        cash_paise=50_000,
        shares=10,
        reserved_shares=4,
    )

    new_buyer, new_seller = settle_trade(
        buyer=buyer,
        seller=seller,
        trade_price_paise=10_000,
        quantity=4,
        buyer_limit_price_paise=10_500,
    )

    # Buyer pays 40_000, releases all 42_000 reserved, receives 4 shares
    assert new_buyer.cash_paise == 60_000
    assert new_buyer.reserved_cash_paise == 0
    assert new_buyer.available_cash_paise == 60_000
    assert new_buyer.shares == 4

    # Seller receives 40_000, loses 4 shares and 4 reserved shares
    assert new_seller.cash_paise == 90_000
    assert new_seller.shares == 6
    assert new_seller.reserved_shares == 0

    # Conservation of total cash and shares
    assert new_buyer.cash_paise + new_seller.cash_paise == buyer.cash_paise + seller.cash_paise
    assert new_buyer.shares + new_seller.shares == buyer.shares + seller.shares


def test_settle_trade_errors() -> None:
    buyer = Account(trader_id="alice", cash_paise=50_000, reserved_cash_paise=20_000)
    seller = Account(trader_id="bob", cash_paise=50_000, shares=5, reserved_shares=2)

    with pytest.raises(SelfTradeError):
        settle_trade(buyer, buyer, 10_000, 1)
    with pytest.raises(InvalidOrderError):
        settle_trade(buyer, seller, 10_500, 1, buyer_limit_price_paise=10_000)
    with pytest.raises(InsufficientCashError):
        settle_trade(buyer, seller, 15_000, 2)  # needs 30_000 reserved
    with pytest.raises(InsufficientSharesError):
        settle_trade(
            Account(trader_id="alice", cash_paise=50_000, reserved_cash_paise=30_000),
            seller,
            10_000,
            3,  # seller only reserved 2
        )
