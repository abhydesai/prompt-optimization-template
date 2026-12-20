"""A meter of one model's calls and dollars, and the harness stop check built on it."""

from collections.abc import Callable
from fractions import Fraction
from threading import Lock

from eval_harness.swap_points import StopCheck  # noqa: TID251

from prompt_optimization.run_settings import ModelBudget, exact_usd

_NOTHING = ModelBudget(0, 0.0)


class Meter:
    """Counts what one model spends, and refuses a call that might pass its caps.

    Dollars are added up exactly: with floats, the last call of a test could be refused
    over a rounding error. A call that timed out may settle from its own thread while
    another call reserves, so a lock guards the counts.
    """

    def __init__(self, cap: ModelBudget, held_back: ModelBudget = _NOTHING) -> None:
        self._cap = cap
        self._held_back = held_back
        self._calls = 0
        self._usd = Fraction(0)
        self._has_refused = False
        self._lock = Lock()

    def can_cover(self, worst_case_usd: float) -> bool:
        """Say whether one more call of this worst case fits, and reserve nothing."""
        with self._lock:
            return self._fits(worst_case_usd)

    def reserve(self, worst_case_usd: float) -> bool:
        """Count one call at its worst case, or give false if it does not fit."""
        with self._lock:
            if not self._fits(worst_case_usd):
                return False
            self._calls += 1
            self._usd += exact_usd(worst_case_usd)
            return True

    def has_refused(self) -> bool:
        """Say whether a call was ever found not to fit, when asked about or reserved."""
        with self._lock:
            return self._has_refused

    def settle(self, worst_case_usd: float, usd: float) -> None:
        """Put the bill of a reserved call in place of its worst case."""
        with self._lock:
            self._usd += exact_usd(usd) - exact_usd(worst_case_usd)

    def release_held_back(self) -> None:
        """Let the calls that follow use the share held back until now."""
        with self._lock:
            self._held_back = _NOTHING

    def spent(self) -> ModelBudget:
        """Give the calls and dollars so far, a call with no bill at its worst case."""
        with self._lock:
            return ModelBudget(self._calls, float(self._usd))

    def _fits(self, worst_case_usd: float) -> bool:
        calls_left = self._cap.calls - self._held_back.calls - self._calls
        usd_left = exact_usd(self._cap.usd) - exact_usd(self._held_back.usd) - self._usd
        fits = calls_left >= 1 and exact_usd(worst_case_usd) <= usd_left
        self._has_refused = self._has_refused or not fits
        return fits


def stop_when_budget_cannot_cover(
    meter: Meter, next_worst_case_usd: Callable[[], float]
) -> StopCheck:
    """Build the check that ends a harness read before a call the meter would refuse.

    The worst case is asked for each time, since it differs from example to example. One
    number for a whole read would be its largest, and would stop a read whose last, small
    examples still fit.
    """
    return lambda: not meter.can_cover(next_worst_case_usd())
