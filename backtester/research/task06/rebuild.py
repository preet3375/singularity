"""Replay data.build_all in a fresh private directory from the stored Yahoo CSVs."""
import contextlib
import io
import json
import platform
import runpy
import shutil
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import yfinance as yf

from source import BASE, REV, SRC, WORK, rows


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def replay(symbols, **kwargs):
    # Restore the grouped columns expected by data.download. No fetch or live window.
    assert kwargs["auto_adjust"] is False and kwargs["group_by"] == "ticker"
    frames = {}
    for symbol in symbols:
        path = SRC / "raw/stocks" / (symbol.removesuffix(".NS") + ".csv")
        frames[symbol] = pd.read_csv(path, index_col="Date", parse_dates=["Date"],
                                     float_precision="round_trip")
    return pd.concat(frames, axis=1)


def main():
    report = dict(revision=REV, python=platform.python_version(),
                  pandas=pd.__version__, yfinance=yf.__version__)
    with tempfile.TemporaryDirectory(dir=WORK, prefix=".replay-") as tmp:
        temp = Path(tmp)
        data = temp / "data"
        shutil.copytree(SRC, data, ignore=shutil.ignore_patterns("processed", "raw"))
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "data/tests"],
            cwd=temp, capture_output=True, text=True,
        )
        print(proc.stdout, proc.stderr)
        report["test_exit"] = proc.returncode
        report["test_result"] = proc.stdout.strip().splitlines()[-1]
        sys.path.insert(0, tmp)
        with patch.object(yf, "download", replay), contextlib.redirect_stdout(io.StringIO()) as log:
            result = runpy.run_module("data.build_all", run_name="__main__")
        report["build"] = result["report"]
        print(log.getvalue())
        for name in ["prices.csv", "flags.csv"]:
            old = SRC / "processed" / name
            new = data / "processed" / name
            a, b = rows(old), rows(new)
            report[name] = dict(original_sha256=digest(old), rebuilt_sha256=digest(new),
                                original_rows=len(a), rebuilt_rows=len(b),
                                different_records=sum(x != y for x, y in zip(a,b)) + abs(len(a)-len(b)))
    print(report)
    (BASE / "rebuild.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
