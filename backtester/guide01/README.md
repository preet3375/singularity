# Guide 01 · Five-day account replay

**Owner** Preet Patel (Member 2)

**Independent validator** Divit Sambodhi (assigned, signature pending)

**Environment** Python 3.14.0, standard library and the team's [Portfolio](../portfolio.py). Codex assisted with implementation, tests and documentation.

## Run from the repository root

```powershell
python -m backtester.guide01.run --output backtester/guide01/actual.txt
python -m backtester.guide01.run --practice --output backtester/guide01/practice/actual.txt
Compare-Object (Get-Content backtester/guide01/practice/expected.txt) (Get-Content backtester/guide01/practice/actual.txt) -SyncWindow 0
```

The first command regenerates [the stock run](actual.txt). The second uses the original [practice input](practice/lab_prices.csv) from Singularity_Week1_Lab.zip. The comparison should print nothing. The automated check compares all lines in order. See the [validation record](VALIDATION.md).

## Data and rule

[lab_prices.csv](lab_prices.csv) contains ICICIBANK on 21–25 October 2024, five consecutive NSE sessions. This is the working stock selection from the team universe. The personal Week 0 ticker is unconfirmed. The source is the team's [processed export](../../data/processed/prices.csv) at `167ba70`, derived from Yahoo Finance via yfinance. Only date, open and close were copied. The prices are expressed in INR to two decimals and match the [five NSE daily reports](../../research/results/week1/spot_checks.csv). No ICICIBANK split or bonus occurs in this window in the [NSE action review](../../research/results/week1/actions.csv). The source files are unchanged.

The fixed rule starts with ₹10,000 and zero shares, buys six shares at the first open and sells all six at the fourth open. The practice rule starts with ₹1,000 and buys five at the second open and sells at the fifth. Each side costs 0.1% of traded value. Both rules are fixed before the loop and use no price signal. The account rejects a purchase it cannot fund including fees.

The CSV must have exactly five unique, increasing dates in YYYY-MM-DD format and positive decimal prices. Validate before the first trade. Calendar continuity and corporate actions are checked during stock selection. The runner does not infer trading holidays.

Each output row gives date, signed trade, shares held, fee, cash, equity, simple stock return (%) and log stock return (%). At the close, equity equals cash plus shares times the close. For successive closes the ratio is today's close divided by the preceding close. The final columns are 100 × (ratio − 1) and 100 × ln(ratio). Day one has no prior close. Decimal accounting retains unrounded fees and uses half-even rounding for two-decimal display.

## Three observations

1. On 23 October the stock fell from ₹1,267.50 to ₹1,251.60, a **1.25% fall**, the largest absolute close-to-close move.
2. The biggest daily equity change was **−₹95.40 on 23 October**. Equity fell from ₹10,010.41 to ₹9,915.01 because six shares each lost ₹15.90 while cash stayed fixed.
3. The 21 October purchase cost ₹7.587 in fees and the 24 October sale cost ₹7.5015. Together they cost **₹15.09** after display rounding. The gross loss of ₹85.50 became a ₹100.59 loss.

The replay assumes full execution at the open and zero slippage. Five observations only check the accounting. A follow-up test could vary costs and opening gaps on a longer, previously unused interval.
