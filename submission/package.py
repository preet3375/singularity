"""Make a data-free ZIP from a checkout. A preview cannot be submitted."""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "horizon.yaml", "Dockerfile", ".dockerignore", ".gitattributes",
    "strategy/main.py", "backtester/main.py", "exchange/main.py", "exchange/protocol.py",
    "bots/main.py", "submission/check.py", "submission/test_submission.py",
    "submission/package.py", "submission/README.md",
}


def source_files():
    # Include the integration files before the first commit, without sweeping in
    # other untracked files such as local credentials or virtual environments.
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode()
    names = set(tracked.rstrip("\0").split("\0")) | REQUIRED
    paths = {Path(name) for name in names}
    parents = {p for path in paths for p in path.parents if p != Path(".")}
    attrs = subprocess.check_output(
        ["git", "check-attr", "-z", "--stdin", "export-ignore"], cwd=ROOT,
        input=b"".join(p.as_posix().encode() + b"\0" for p in paths | parents),
    ).decode().split("\0")
    ignored = {Path(name) for name, _, value in zip(*[iter(attrs)] * 3) if value == "set"}
    for path in sorted(paths):
        if path in ignored or ignored.intersection(path.parents):
            continue
        if (ROOT / path).is_symlink() or path.name.startswith(".env") or path.suffix in (
            ".key", ".pem", ".db", ".sqlite", ".zip", ".exe", ".pyc"
        ):
            raise ValueError(f"Unexpected file {path}")
        if path.suffix == ".csv" and path.as_posix() != "exchange/guide02/worksheet.csv":
            raise ValueError(f"Check for price data before packaging {path}")
        yield path.as_posix()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true", help="Test the ZIP before team ID is known")
    args = parser.parse_args()
    config = (ROOT / "horizon.yaml").read_text(encoding="utf-8")
    match = re.search(r"^team: ([a-z0-9]+(?:-[a-z0-9]+)*)$", config, re.M)
    if not match or (match[1] == "replace-with-team-id" and not args.preview):
        parser.error("Set the exact registered Team ID in horizon.yaml first.")
    output = ROOT / "submission/out"
    output.mkdir(exist_ok=True)
    name = "PREVIEW-DO-NOT-SUBMIT" if args.preview else match[1]
    target = output / f"{name}-week1.zip"
    with tempfile.TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        archive = folder / "source.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
            for path in source_files():
                package.write(ROOT / path, path)
        with ZipFile(archive) as package:
            if (not REQUIRED.issubset(package.namelist()) or len(package.filelist) > 20000
                    or archive.stat().st_size > 50_000_000
                    or sum(i.file_size for i in package.filelist) > 1_000_000_000):
                raise ValueError("The archive is incomplete or too large")
            package.extractall(folder / "test")
        subprocess.run([sys.executable, "submission/check.py"], cwd=folder / "test",
                       check=True, timeout=150)
        archive.replace(target)
    print(f"{target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
