"""Check that the import comes from this checkout."""

from pathlib import Path

import backtester


def test_imports_local_backtester() -> None:
    expected = Path(__file__).resolve().parents[1] / "__init__.py"
    assert Path(backtester.__file__).resolve() == expected
