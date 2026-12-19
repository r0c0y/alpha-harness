"""What a candidate Alpha adds to the submitted book, not just how good it looks alone.

Ported from the research pipeline this fork serves (``~/worldquant/research.py``), so both give
the same numbers on the same PnL:

- **CAL gain**: the long-only max-Sharpe (tangency) mix of the submitted Alphas' daily PnL, with
  the candidate minus without it. Submitted Alphas cannot be shorted, so a candidate cannot look
  useful only as a hedge.
- **Merged gain**: the same for the plain equal-dollar sum, which is how BRAIN merges a book.
- **Max correlation**: the candidate's highest daily-PnL correlation with any submitted Alpha.

Every figure uses the last :data:`YEARS` years of daily PnL. :func:`tier` turns them into the
pipeline's banking tiers, its thresholds copied from the same file.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import numpy as np

YEARS = 4
MIN_DAYS = 100
TRADING_DAYS = 252

# research.py thresholds (2026-12): hard self-correlation cap, a softer cap above which the
# gain must be larger, and the reserve tiers used on days with no full-gate Alpha.
SELF_CORR_CAP = 0.25
SOFT_CORR_CAP = 0.20
SOFT_CAL_GAIN = 0.10
MIN_CAL_GAIN = 0.05
RESERVE_CAL_GAIN = 0.03
RESERVE2_CORR_CAP = 0.35
RESERVE2_CAL_GAIN = 0.0

Tier = Literal["full", "reserve", "reserve2"]
Days = dict[date, float]


@dataclass(frozen=True, slots=True)
class Fit:
    cal_gain: float
    merged_gain: float
    max_corr: float | None
    max_corr_with: str | None
    tier: Tier | None


def _years_before(day: date, years: int = YEARS) -> date:
    """The same calendar day ``years`` earlier (29 February falls back to the 28th)."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


Arrays = tuple[np.ndarray, np.ndarray]  # date ordinals ascending, daily PnL


def _arrays(days: Days) -> Arrays:
    ordered = sorted(days)
    return (
        np.fromiter((d.toordinal() for d in ordered), dtype=np.int64, count=len(ordered)),
        np.fromiter((days[d] for d in ordered), dtype=float, count=len(ordered)),
    )


def _cutoff(last: int) -> int:
    """Ordinal of the day :data:`YEARS` calendar years before ``last``."""
    return _years_before(date.fromordinal(int(last))).toordinal()


def long_only_sharpe(m: np.ndarray) -> float:
    """Annualised max Sharpe of a non-negative mix of the columns of ``m`` (daily PnL).

    Active set: solve, drop the columns that came out negative, solve again.
    """
    if m.shape[0] < 2 or m.shape[1] == 0:
        return 0.0
    mu_all = m.mean(axis=0)
    cov_all = np.atleast_2d(np.cov(m, rowvar=False))
    cols = list(range(m.shape[1]))
    while cols:
        mu, cov = mu_all[cols], cov_all[np.ix_(cols, cols)]
        try:
            w = np.linalg.solve(cov, mu)
        except np.linalg.LinAlgError:
            w = np.linalg.lstsq(cov, mu, rcond=None)[0]
        if (w >= 0).all():
            return float(np.sqrt(max(float(mu @ w), 0.0)) * np.sqrt(TRADING_DAYS))
        cols = [c for c, x in zip(cols, w, strict=True) if x > 0]
    return 0.0


def merged_sharpe(m: np.ndarray) -> float:
    """Annualised Sharpe of the equal-dollar sum of the columns of ``m``."""
    if m.shape[0] < 2 or m.shape[1] == 0:
        return 0.0
    s = m.sum(axis=1)
    sd = float(s.std(ddof=1))
    return float(s.mean() / sd * np.sqrt(TRADING_DAYS)) if sd > 0 else 0.0


def max_correlation(candidate: Arrays, book: dict[str, Arrays]) -> tuple[float | None, str | None]:
    """Highest daily-PnL correlation with a book member over the candidate's last :data:`YEARS`
    years, skipping days where both are flat and pairs sharing under :data:`MIN_DAYS` days."""
    days, pnl = candidate
    if not len(days):
        return None, None
    recent = days >= _cutoff(days[-1])
    days, pnl = days[recent], pnl[recent]
    best, who = -1.0, None
    for alpha_id, (other_days, other_pnl) in book.items():
        _, mine, theirs = np.intersect1d(days, other_days, assume_unique=True, return_indices=True)
        a, b = pnl[mine], other_pnl[theirs]
        moving = (a != 0) | (b != 0)
        a, b = a[moving], b[moving]
        if len(a) < MIN_DAYS or a.std() == 0 or b.std() == 0:
            continue
        c = float(np.corrcoef(a, b)[0, 1])
        if c > best:
            best, who = c, alpha_id
    return (best, who) if who is not None else (None, None)


def tier(corr: float | None, gain: float, merged: float) -> Tier | None:
    """The pipeline's banking tier for these figures, or ``None``."""
    need = SOFT_CAL_GAIN if corr is not None and corr > SOFT_CORR_CAP else MIN_CAL_GAIN
    low = merged <= 0 or (corr is not None and corr > SELF_CORR_CAP) or gain < RESERVE_CAL_GAIN
    if low:
        ok = gain >= RESERVE2_CAL_GAIN and (corr is None or corr <= RESERVE2_CORR_CAP)
        return "reserve2" if ok else None
    if gain < need:
        ok = gain >= RESERVE_CAL_GAIN and (corr is None or corr <= SELF_CORR_CAP)
        return "reserve" if ok else None
    return "full"


class Book:
    """The submitted book, read once; :meth:`fit` then scores any number of candidates."""

    def __init__(self, members: dict[str, Days]) -> None:
        self.members = {a: _arrays(d) for a, d in members.items() if d}
        series = list(self.members.values())
        shared = np.empty(0, dtype=np.int64)
        if series:
            shared = series[0][0]
            for days, _ in series[1:]:
                shared = np.intersect1d(shared, days, assume_unique=True)
        self.dates = shared
        self.matrix = (
            np.column_stack([pnl[np.searchsorted(days, shared)] for days, pnl in series])
            if series and len(shared)
            else np.empty((0, len(series)))
        )
        recent = self.matrix[shared >= _cutoff(shared[-1])] if len(shared) else self.matrix
        self.tangency = long_only_sharpe(recent)
        self.merged = merged_sharpe(recent)

    def fit(self, candidate: Days) -> Fit:
        days, pnl = _arrays(candidate)
        common, mine, theirs = np.intersect1d(
            self.dates, days, assume_unique=True, return_indices=True
        )
        if self.members and len(common):
            keep = common >= _cutoff(common[-1])
            m = np.column_stack([self.matrix[mine][keep], pnl[theirs][keep]])
        elif not self.members and len(days):
            m = pnl[days >= _cutoff(days[-1])][:, None]
        else:
            m = np.empty((0, len(self.members) + 1))
        gain = long_only_sharpe(m) - self.tangency
        merged = merged_sharpe(m) - self.merged
        corr, who = max_correlation((days, pnl), self.members)
        return Fit(gain, merged, corr, who, tier(corr, gain, merged))


if __name__ == "__main__":
    import random
    import sys

    found: dict[str, bool] = {}
    rng = random.Random(7)
    start = date(2020, 1, 1)
    dates = [start + timedelta(days=i) for i in range(1600)]

    def noise(scale: float = 1.0) -> Days:
        return {d: rng.gauss(0, scale) for d in dates}

    base = [noise() for _ in range(4)]
    book_days = {f"b{i}": {d: s[d] + 0.08 for d in dates} for i, s in enumerate(base)}
    book = Book(book_days)
    twin = {d: book_days["b0"][d] + rng.gauss(0, 0.1) for d in dates}
    fresh = {d: v + 0.08 for d, v in noise().items()}
    found["a book has a positive tangency Sharpe"] = book.tangency > 0
    found["the tangency beats the equal-dollar merge"] = book.tangency >= book.merged - 1e-9
    found["a near-copy correlates above 0.95"] = (book.fit(twin).max_corr or 0) > 0.95
    found["a near-copy is refused"] = book.fit(twin).tier is None
    found["an independent earner raises the CAL"] = book.fit(fresh).cal_gain > MIN_CAL_GAIN
    found["an independent earner is full tier"] = book.fit(fresh).tier == "full"
    found["no book member, no correlation"] = Book({}).fit(fresh).max_corr is None
    found["tier: over the hard cap is never full"] = tier(0.26, 1.0, 1.0) == "reserve2"
    found["tier: soft cap needs 0.10"] = (tier(0.21, 0.09, 0.1), tier(0.21, 0.1, 0.1)) == (
        "reserve",
        "full",
    )
    failed = [k for k, ok in found.items() if not ok]
    if failed:
        raise SystemExit("FAILED: " + "; ".join(failed))
    sys.stdout.write(f"{len(found)} cases as expected\n")
