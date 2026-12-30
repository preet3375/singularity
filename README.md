# Singularity

Python team project for researching strategies on historical NSE prices and
simulating a stock exchange with virtual money.

## Week 1 submission

See [submission instructions](submission/README.md) for the four Event
Horizon entry points, the offline Docker test and data-free ZIP packaging.
Run `python submission/check.py` from the root with Python 3.11 or later.
Set the exact public Team ID in [horizon.yaml](horizon.yaml) before packaging.

## Team and review assignments

| Component | Builder | Independent validator |
| --- | --- | --- |
| [Data pipeline](data/README.md) | Chintan Makvana (Member 1) | Preet Patel (Member 2) |
| [Backtester](backtester/README.md) | Preet Patel | Divit Sambodhi (Member 3) |
| [Exchange](exchange/README.md) | Divit Sambodhi | Chintan Makvana |
| [Bots](bots/README.md) | Divit Sambodhi | Preet Patel |
| [Research](research/README.md) | Preet Patel | Chintan Makvana |
| [Trading strategy](strategy/main.py) | Chintan Makvana | Divit Sambodhi |

[CODEOWNERS](.github/CODEOWNERS) routes reviews by path. Update it when a
component moves, a reviewer changes or a new path needs a different reviewer.
For shared files
and any work by the usual validator, request an independent teammate manually.

## Run tests

From the repository root in PowerShell with Python 3.14 installed, set up once
and run all discovered tests. The first install needs package access.

```powershell
$Python = Join-Path $HOME 'AppData\Local\Python\pythoncore-3.14-64\python.exe'
if (!(Test-Path $Python)) { $Python = 'python' }
& $Python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

For one component, append its test path, for example `backtester/tests`.
The [Task 06 archive](backtester/research/task06/README.md) has separate replay
instructions. Keep raw downloads local. Some older inputs are still tracked
and used by reconciliation tests. Preserve those until replacement fixtures
and a reproducible rebuild are in place.

## One task per pull request

1. Start with a clean working tree. Check `git status` and your Git name and
   verified email. Run `git switch main`, `git pull --ff-only` and then
   `git switch -c backtester/task-07-execution`, substituting the task name.
2. Confirm the event's AI rules and any interface decisions. Make focused
   commits under your own identity. Add a test with an independent expected
   result. Update the component README for changed behavior or commands.
3. Run the tests. Add a row or short section to [VALIDATION.md](VALIDATION.md)
   using its template. Record the tested code commit, actual results and any
   open issues. Leave the decision pending. A separate evidence commit can
   reference the implementation commit without referring to itself.
4. Run `git fetch origin` and `git merge origin/main` on the task branch.
   Preserve other entries if the log conflicts. Retest any changed code and
   update the evidence. Push with `git push -u origin HEAD`.
5. Open a PR to `main`. Link the README and validation section on the branch,
   include test results and request the assigned reviewer. Link audit fixes
   with `Fixes #<issue>`. Ask each affected component's validator to review.
6. The independent reviewer runs their own checks and records the revision,
   result, name and date. They can commit their entry to the task branch
   before approving the final revision on GitHub. New pushes dismiss stale
   approvals. Resolve conversations, check tests, merge with a merge commit
   and delete the completed task branch.

## At each checkpoint

Review the week's entries together, link outstanding issues and obtain the
validators' dated decisions. Record the exact submitted revision with an
annotated tag such as `week2`. Confirm the intended commit before tagging a
past checkpoint. Keep the original history and actual review dates.

## Repository settings

Keep PRs, one or more independent approvals, resolved conversations and
merge commits required on `main`. Block force pushes. After the first
successful [PR test run](.github/workflows/tests.yml), add `Python tests`
as a required check. Before requiring code owner approval, confirm each
listed account has write access and ensure a second eligible reviewer is
listed for any path where the usual validator also contributes code.
