# Backtester interface checklist

## Confirmed scope and evidence

- Task 01 specifies Python only, offline setup, virtual money only and these input names in order
  `date,ticker,open,high,low,close,volume`.
- Task 02's [local loader](data_loader.py) reads these seven columns, rejects
  duplicate date/ticker pairs and returns observed bars in date-then-ticker order.
  It leaves gaps intact and does not modify the source file. Member 2 specified
  decimal volume and excluded `adj_close` from this input.
- Task 03's [history view](history.py) exposes bounded snapshots of completed
  bars. In the local prototype, the open snapshot stops at the prior close.
  The close snapshot includes all symbols observed through that session.
- Task 04's [local portfolio](portfolio.py) accepts executed fills with stable
  caller-supplied IDs. Prices, fees and cash use Decimal INR. Whole shares,
  no borrowing and no shorting are local assumptions pending confirmation.
- Task 05's [local valuation](valuation.py) uses closing marks and assumes no
  external cash flows. Missing held marks raise by default. Optional earlier
  marks are flagged for valuation only. A zero return base gives `None`.
- The [exchange contract](../exchange/README.md) uses direct Python calls, one symbol
  (default `SING`), integer paise, whole shares and sequence ordering. These facts apply
  to the exchange. Its [interface tests](../exchange/tests/test_interface.py) expect stubs.
- No organizer rulebook, team interface agreement or AI policy was supplied or found
  on this branch. Organizer approval and AI permissions remain unknown.

## Local proposals only

These proposals still need team or organizer confirmation.

| Topic | Candidate for local tests |
| --- | --- |
| Runner | Call `run_backtest(bars, strategy, config)` in Python with in-memory rows. |
| Signals or weights | Strategy returns target portfolio fractions by ticker. An omitted ticker has zero target weight. |
| Units | Keep decimal INR throughout local accounting. Express weights as fractions of equity. |
| Timing | Earliest fill is the next session's open. Ignore final-session signals with no next session. |
| Costs | Use zero fees and slippage for smoke fixtures only. Keep both explicit in basis points per side. |
| Missing bars | A future runner could flag missing expected bars and stop the run. The loader does not assume a calendar. |
| Limits | Require starting cash as an input. Start with no positions, long only, no leverage and total weight at most 1. |
| Outputs | Return dated cash, holdings and equity, a fill log with costs, and data warnings in memory. |

## Open questions for Member 1

In the known `origin/member1` snapshot at `b87d796`, `data/README.md` describes
seven title-case columns. The actual `data/processed/prices.csv` header includes
`adj_close` before `volume`. The loader accepts the first volume value, `866378.0`,
but the extra column still prevents loading that export.

- [ ] **Input** Has Member 1 supplied the seven-column export without `adj_close`?
- [ ] **Units** What date format, timezone, ticker convention, price scale, precision and volume units should we expect?
- [ ] **Adjustments** Are OHLC and volume split-adjusted? How should we handle dividends?
- [ ] **Coverage** Which trading calendar and ticker universe define expected bars? How are duplicates, suspensions, zero volume, gaps and quality flags represented?

## Open questions for organizers

- [ ] **Rules and AI** Which version of the rules applies? Is AI allowed for tutoring, review, generated code, tests or documentation? What disclosures are required?
- [ ] **Runner** Which Python version, dependencies, entry point, arguments and return types are required? Should runs use historical bars, the single-symbol exchange or both?
- [ ] **Strategy** Are outputs signals, orders or target weights? What do their values and omitted tickers mean? Who sizes positions and rounds quantities?
- [ ] **Units and timing** What currency, tick size, session cutoff, execution price, rebalance frequency and final-bar treatment apply?
- [ ] **Visibility** When does a new symbol become eligible, what is observable at the open and how much history is allowed?
- [ ] **Costs** Which fees, taxes, spreads and slippage apply, in what units, on which sides, and with what rounding?
- [ ] **Fills** Who provides stable execution IDs for retries and partial fills? What precision and rounding rules apply at settlement?
- [ ] **Missing bars** What happens to pending orders and valuations when a ticker has no valid bar? Is a stale close allowed and for how long?
- [ ] **Returns** Which valuation cutoff, zero-base handling and return precision should the official reports use?
- [ ] **Limits** What starting balances, universe, shorting, leverage, concentration, turnover and liquidity limits apply?
- [ ] **Outputs** Which file formats, fields, metrics, benchmark, evaluation dates and scoring rules are required?
