# Backtester interface checklist

## Confirmed scope and evidence

- Task 01 specifies Python only, offline setup, virtual money only and these input names in order
  `date,ticker,open,high,low,close,volume`. The package does not read or modify data.
- The [exchange contract](../exchange/README.md) uses direct Python calls, one symbol
  (default `SING`), integer paise, whole shares and sequence ordering. These facts apply
  to the exchange. Its [interface tests](../exchange/tests/test_interface.py) expect stubs.
- No organizer rulebook, team interface agreement or AI policy was supplied or found
  on this branch. Organizer approval and AI permissions remain unknown.

## Local proposals only

Nothing below is implemented or agreed. The open questions refer to these proposals.

| Topic | Candidate for local tests |
| --- | --- |
| Runner | Call `run_backtest(bars, strategy, config)` in Python with in-memory rows. |
| Bars | One row per session and ticker, sorted by date then ticker. Reject duplicates. |
| Signals or weights | Strategy returns target portfolio fractions by ticker. An omitted ticker has zero target weight. |
| Units | Use ISO dates, INR input prices, integer paise for cash, whole shares for quantity and volume. Express weights as fractions of equity. |
| Timing | Expose data through the session close. Earliest fill is the next session's open. Ignore final-session signals with no next session. |
| Costs | Use zero fees and slippage for smoke fixtures only. Keep both explicit in basis points per side. |
| Missing bars | Flag missing expected bars and stop the run. Never fabricate prices or treat scheduled holidays as gaps. |
| Limits | Require starting cash as an input. Start with no positions, long only, no leverage and total weight at most 1. |
| Outputs | Return dated cash, holdings and equity, a fill log with costs, and data warnings in memory. |

## Open questions for Member 1

The local `member3` snapshot at `a6c0b51` has a seven-field title-case header in
`data/README.md`. Its `data/config.py` lists lowercase fields plus `adj_close`.
Neither file is present on this branch.

- [ ] **Input** Which processed file or Python object is authoritative? Can you share a sample header and row and confirm casing, order and extra fields?
- [ ] **Units** What date format, timezone, ticker convention, price scale, precision and volume units should we expect?
- [ ] **Adjustments** Are OHLC and volume split-adjusted? How should we handle dividends and any separate `adj_close`?
- [ ] **Coverage** Which trading calendar and ticker universe define expected bars? How are duplicates, suspensions, zero volume, gaps and quality flags represented?

## Open questions for organizers

- [ ] **Rules and AI** Which version of the rules applies? Is AI allowed for tutoring, review, generated code, tests or documentation? What disclosures are required?
- [ ] **Runner** Which Python version, dependencies, entry point, arguments and return types are required? Should runs use historical bars, the single-symbol exchange or both?
- [ ] **Strategy** Are outputs signals, orders or target weights? What do their values and omitted tickers mean? Who sizes positions and rounds quantities?
- [ ] **Units and timing** What currency, tick size, session cutoff, execution price, rebalance frequency and final-bar treatment apply?
- [ ] **Costs** Which fees, taxes, spreads and slippage apply, in what units, on which sides, and with what rounding?
- [ ] **Missing bars** What happens to pending orders and valuations when a ticker has no valid bar?
- [ ] **Limits** What starting balances, universe, shorting, leverage, concentration, turnover and liquidity limits apply?
- [ ] **Outputs** Which file formats, fields, metrics, benchmark, evaluation dates and scoring rules are required?
