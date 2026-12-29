# Research and data review

Member 2 owns strategy evaluation. Member 1 reviews the research. Keep new
experiment outputs under [results](results/) in separate run directories.
Record the code revision, input version, evaluation dates, assumptions, costs,
seed, commands and outcomes, including failed runs. Link the evidence in
[VALIDATION.md](../VALIDATION.md).

## Week 1 data handoff

The [original Task 06 review](../backtester/research/task06/README.md) targets
`b87d796` and stays at its original path so its replay commands keep working.
The [current review](WEEK1_DATA_REVIEW.md) checks the same 50-stock data tree
at `e949752` and `167ba70`. The [20 comparisons](results/week1/sample.csv)
and [isolated replay](results/week1/rebuild.json) are complete. The technical
decision is on hold for series eligibility, adjustment consistency and the
missing historical ledger. The two samples belong to different datasets.

For the current handoff, Member 2 checks Member 1's data. Because Member 2
also authored the data changes in PR #6, have another teammate independently
verify those changes and record the scope of that review separately.
