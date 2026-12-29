# Guide 02 · Order book replay

Owner Divit Sambodhi · Independent validator Chintan Makvana (pending)  
Python 3.11+ standard library, tested with CPython 3.14.3. Codex assisted with code, tests and documentation.

## Run from the repository root

```powershell
python -m exchange.guide02.book exchange/guide02/orders.txt --output exchange/guide02/actual.txt
python exchange/guide02/book.py exchange/guide02/tests/my_test/orders.txt
python -m pytest -q exchange/tests/test_week1.py -k exact
python -m pytest -qs exchange --durations=3
python -m pytest -q
python -m pytest -q exchange/validation/check_week1.py
```

Install the repository requirements for the full suite and cross-checks. Without a path the program reads orders.txt in the working directory if present, otherwise the bundled main case. From a case directory run `python ../../book.py`. Output goes to stdout and optionally to a UTF-8 file with LF endings. Use a separate output path. Tests compare every line in order, allowing platform line endings.

## Protocol

One whitespace-separated event per line, one stock. B buys, S sells. Limit prices are positive whole rupees, quantities positive whole shares. Multiply by 100 on entry and divide by 100 on output. IDs are case-sensitive tokens unique across accepted orders for the entire replay.

```text
L id B|S price quantity
M id B|S 0 quantity
X id

REST id price quantity
FILL incoming_id resting_id price quantity
CANCEL id quantity
EXPIRE id quantity
REJECT id
OPEN id side price quantity
```

Fills print before any REST or EXPIRE. CANCEL and EXPIRE report the unused quantity. OPEN lists survivors in arrival order. Blank lines are skipped. Malformed events print REJECT with the second token or ? when absent. Invalid rows and unknown cancels do not claim IDs.

This offline exercise has no accounts, ownership or network protocol. Use [Exchange](../README.md) for funded trading. See [design](DESIGN.md), [checks and sign-off](VALIDATION.md) and the [original worksheet](worksheet.csv). The lab supplied the main case, six test pairs and worksheet. The seventh test is team-authored with Codex assistance. No reference program is bundled.

## Week 1 checklist

- [x] Exchange markets, Guide 02 adapter, actual output, design, custom case and regressions
- [x] Automated cross-checks of both merged PRs and repository tests
- [ ] Divit works all ten worksheet rows by hand and compares each action and queue with the checks below
- [ ] Chintan predicts and runs all eight cases, checks funded partial fill and cancellation, then dates and signs
- [ ] Divit personally reviews [Guide 01 and data evidence](../validation/README.md), records predictions and calculator result, reruns and signs on the actual review date
- [ ] Confirm Preet's Week 0 ticker, review the diff and attach the final revision and PR link when available

<details>
<summary>Generated worksheet check, open after doing the arithmetic</summary>

Each entry gives ID, remaining shares and price. Read each side best first. These are comparison values only. No completed manual worksheet was supplied.

| Event | Action | Bids | Asks | Cumulative shares |
|---|---|---|---|---:|
|1|Rest A|—|A 4@102|0|
|2|Rest B|—|B 3@101, A 4@102|0|
|3|Rest C|—|B 3@101, C 5@101, A 4@102|0|
|4|Rest D|D 6@99|B 3@101, C 5@101, A 4@102|0|
|5|E buys 3 from B and 3 from C at 101|D 6@99|C 2@101, A 4@102|6|
|6|Cancel C's 2|D 6@99|A 4@102|6|
|7|F buys 4 from A at 102, expires 2|D 6@99|—|10|
|8|Rest G behind D|D 6@99, G 2@99|—|10|
|9|H sells 6 to D and 1 to G at 99|G 1@99|—|17|
|10|Reject cancel of filled D|G 1@99|—|17|

</details>
