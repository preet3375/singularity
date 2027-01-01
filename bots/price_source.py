"""Fair-price generators for simulated market runs.

All prices are whole integers in paise (at least 1 paise).
"""

from typing import Optional, Protocol, Union, runtime_checkable

import numpy as np


@runtime_checkable
class PriceSource(Protocol):
    """Minimal interface for producing one fair price in paise per step."""

    @property
    def current_price(self) -> int:
        """Latest fair price in paise (>= 1)."""

    def next_price(self, step: int) -> int:
        """Advance to ``step`` and return the next fair price in paise (>= 1)."""


class RandomWalkPriceSource:
    """Seeded integer random walk around a starting price in paise."""

    def __init__(
        self,
        start_price_paise: int = 10_000,
        step_std_paise: float = 40.0,
        drift_paise: float = 0.0,
        seed: Optional[Union[int, np.random.SeedSequence]] = None,
    ) -> None:
        if (
            not isinstance(start_price_paise, int)
            or isinstance(start_price_paise, bool)
            or start_price_paise < 1
        ):
            raise ValueError(
                f"start_price_paise must be a positive integer >= 1 (got {start_price_paise!r})"
            )
        if step_std_paise < 0:
            raise ValueError(
                f"step_std_paise must be non-negative (got {step_std_paise!r})"
            )

        self._current_price = start_price_paise
        self._step_std_paise = float(step_std_paise)
        self._drift_paise = float(drift_paise)
        self._has_explicit_seed = seed is not None
        self._rng = np.random.default_rng(0 if seed is None else seed)

    @property
    def current_price(self) -> int:
        """Latest fair price in paise."""
        return self._current_price

    @property
    def has_explicit_seed(self) -> bool:
        """Whether the caller supplied an explicit seed on construction."""
        return self._has_explicit_seed

    def set_rng(self, rng: np.random.Generator) -> None:
        """Replace the internal NumPy generator (used by Simulation seeding)."""
        self._rng = rng

    def next_price(self, step: int) -> int:
        """Return the next random-walk price in paise, clamped to at least 1."""
        if not isinstance(step, int) or isinstance(step, bool) or step < 0:
            raise ValueError(f"step must be a non-negative integer (got {step!r})")

        if self._step_std_paise == 0.0:
            delta = int(round(self._drift_paise))
        else:
            delta = int(round(float(self._rng.normal(self._drift_paise, self._step_std_paise))))

        self._current_price = max(1, self._current_price + delta)
        return self._current_price
