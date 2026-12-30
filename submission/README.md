# Week 1 submission

Set `team` in the root [horizon.yaml](../horizon.yaml) to the exact registered
Team ID. The login code belongs only on the submission site.

From the project root with Python 3.11+ and Git, run

```powershell
python submission/check.py
python submission/package.py
```

Use `--preview` on the second command while waiting for the ID. The normal
command refuses the placeholder. It checks a fresh extraction, then writes
`submission/out/<team>-week1.zip`. It includes tracked files from the working
tree plus the required integration files. Commit any extra new files first.
Check the branch and push the finalized source before submitting. The
[portal](https://t8r5rneo7g.execute-api.ap-south-1.amazonaws.com) takes one ZIP.
Review the team shown on sign-in, upload, press Submit and check the results.

For an offline container check in PowerShell, run

```powershell
docker build -t singularity-w1 -f Dockerfile .
docker run --rm --network none --cpus 2 --memory 4g -v "${PWD}/submission:/check:ro" singularity-w1 python /check/check.py
```

The image only needs the Python standard library. The check launches the exact
four Python commands in the manifest, using disposable CSVs, four TCP clients
and a local step simulator. The simulator runs ten sessions at different tick
sizes. These are local examples. Only the portal runs the official hidden cases.

## Program boundaries

- Strategy uses the symbols observed each day. It targets equal weights across
  90% of capital with a 20% cap per ticker. Unallocated capital stays in cash.
- [Backtester v1](https://github.com/GAURAVSVNIT/Singularity_Starter_Pack/blob/main/docs/backtester_spec_v1.md)
  executes the latest earlier decision at the next tradable open using fractional
  shares. It handles halts and proportional costs. The separate whole-share
  research runner and Guide 01 replay retain their own assumptions.
- [Contract 2](https://github.com/GAURAVSVNIT/Singularity_Starter_Pack/blob/main/docs/contract2_v1.md)
  uses the project's order book and matching engine. Per-connection ownership
  is separate from order identity. The simulator handles settlement, so a client
  can match its own quotes. The local account-based API retains its own rules.
- The bot quotes at available best prices, reserves outstanding inventory,
  and waits for confirmation before replacing a quote. Connect it to a step
  simulator. A bare exchange does not issue step messages.

Specs checked at Starter Pack revision `077be06`. The source archive excludes
market-price datasets and test fixtures via [export rules](../.gitattributes).
Use a Git checkout with the development requirements for the full research
test suite. The two reported summaries are reserved for later reporting.
