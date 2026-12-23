"""Extract only the pinned data tree, never the user's working tree."""
import csv
import io
import random
import subprocess
from pathlib import Path
from zipfile import ZipFile

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
WORK = BASE / "work"
REV = "b87d7968006aa9f300e6fe6d0524ab631c30c961"
SEED = 606
SRC = WORK / ".source" / REV / "data"
NSE = WORK / "nse"


def extract():
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", REV, "data"], cwd=ROOT
    )
    with ZipFile(io.BytesIO(archive)) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            target = SRC.parent / entry.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            content = z.read(entry)
            if target.exists():
                if target.read_bytes() != content:
                    raise ValueError(f"Modified local review cache {target}")
            else:
                target.write_bytes(content)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def sample(prices):
    keys = sorted({(r["date"], r["ticker"]) for r in prices})
    return random.Random(SEED).sample(keys, 20)


if __name__ == "__main__":
    extract()
    prices = rows(SRC / "processed/prices.csv")
    print(len(prices), sample(prices))
