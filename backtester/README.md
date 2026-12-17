# Singularity backtester

Member 2's Task 01 prototype contains an importable Python package and a smoke
test. It has no runner or trading logic. No market data or credentials are needed.

The requested input columns are `date,ticker,open,high,low,close,volume`.
See the [interface checklist](INTERFACE_CHECKLIST.md) for the exchange contract,
local proposals and questions awaiting confirmation.

## PowerShell setup

Run from the repository root. This machine has Python 3.14.0 at the path below.
Using the executable directly avoids Windows app aliases. On another machine,
set `$Python` to the installed interpreter's path.

For a fresh setup, create the ignored virtual environment and install pytest
there. The install needs package access. Skip setup if this environment is ready.

```powershell
$Python = Join-Path $HOME 'AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $Python --version
& $Python -m venv .\backtester\.venv
$TestPython = '.\backtester\.venv\Scripts\python.exe'
& $TestPython -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: pytest
```

## Offline checks

Run these from the same repository root, including in a new PowerShell session.
The first pytest run checks the import. The second runs the full checkout's tests.

```powershell
$TestPython = '.\backtester\.venv\Scripts\python.exe'
& $TestPython --version
& $TestPython -B -m pytest --version
& $TestPython -B -m pytest -p no:cacheprovider -q backtester/tests/test_smoke.py
& $TestPython -B -m pytest -p no:cacheprovider -q
& $TestPython -B -c "import backtester; print(backtester.__file__)"
```

The smoke test derives the expected path from the test file's location. The
printed path should point to this checkout's `backtester\__init__.py`.

Verified locally with pytest 9.2.0. If the team adds shared development
dependencies, consider listing pytest there. The package has no runtime dependencies.
