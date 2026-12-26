"""Progress: how the research has gone, day by day.

Everything here is read off what is already stored: the vault's Alphas (when each was
created, what BRAIN's checks said, when it was submitted) and the engine's simulation records
(which lab asked for it, when it finished). Nothing is asked of BRAIN, so the page that draws
it costs no allowance.

Days are BRAIN's days (:data:`PLATFORM_TZ`), the clock its Date Created and daily allowance
count on. An Alpha "passed" when :func:`verdict` calls it submittable and its Sharpe is
plausible, whether or not it was submitted since, because progress is what was found.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..brain.filters import PLATFORM_TZ
from .yields import checks_of, implausible, is_submitted, lab_of, verdict

CALENDAR_DAYS = 53 * 7
OUTSIDE = "outside"
"""The lab of an Alpha no harness simulation record names: made on BRAIN itself, or before."""

FINISHED_OK = frozenset({"COMPLETE", "WARNING"})
FINISHED_BAD = frozenset({"ERROR", "FAILED", "TIMEOUT", "REJECTED"})


def platform_day(moment: datetime | date | None) -> date | None:
    """The BRAIN day of a naive-UTC (or aware) timestamp the stores keep."""
    if moment is None:
        return None
    if not isinstance(moment, datetime):
        return moment
    aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return aware.astimezone(PLATFORM_TZ).date()


@dataclass(slots=True)
class Tally:
    simulated: int = 0
    passed: int = 0
    pending: int = 0
    submitted: int = 0
    best_sharpe: float | None = None

    def add(self, judged: str | None, sharpe: float | None) -> None:
        self.simulated += 1
        if judged == "passed":
            self.passed += 1
        elif judged == "pending":
            self.pending += 1
        if sharpe is not None and (self.best_sharpe is None or sharpe > self.best_sharpe):
            self.best_sharpe = sharpe

    def wire(self) -> dict[str, Any]:
        return {
            "simulated": self.simulated,
            "passed": self.passed,
            "pending": self.pending,
            "submitted": self.submitted,
            "best_sharpe": self.best_sharpe,
            "yield_rate": self.passed / self.simulated if self.simulated else None,
        }


@dataclass(slots=True)
class Judged:
    alpha_id: str
    created: date | None
    submitted: date | None
    sharpe: float | None
    judged: str | None
    scope: tuple[str | None, int | None, str | None]


def judge(row: dict[str, Any]) -> Judged:
    """One stored Alpha, reduced to what progress counts."""
    raw = row.get("sharpe")
    sharpe = float(raw) if isinstance(raw, int | float) else None
    plausible = sharpe is None or not implausible(sharpe)
    found = verdict(checks_of(row.get("checks")), row.get("simulation_mode"))
    judged = (
        "passed"
        if found == "submittable" and plausible
        else "pending"
        if found == "pending"
        else "refused"
        if found == "refused" or not plausible
        else None
    )
    return Judged(
        alpha_id=str(row["alpha_id"]),
        created=platform_day(row.get("date_created")),
        submitted=platform_day(row.get("date_submitted")) if is_submitted(row) else None,
        sharpe=sharpe if plausible else None,
        judged=judged,
        scope=(row.get("region"), row.get("delay"), row.get("universe")),
    )


@dataclass(slots=True)
class Sims:
    completed: Counter[date] = field(default_factory=Counter)
    failed: Counter[date] = field(default_factory=Counter)


def count_sims(records: list[tuple[datetime | None, str]]) -> Sims:
    """Finished simulations per BRAIN day, good and bad, from ``(finished_at, status)``."""
    sims = Sims()
    for finished, status in records:
        day = platform_day(finished)
        if day is None:
            continue
        if status in FINISHED_OK:
            sims.completed[day] += 1
        elif status in FINISHED_BAD:
            sims.failed[day] += 1
    return sims


def _streak(active: set[date], today: date) -> int:
    """Consecutive active days ending today, or yesterday when today has not started yet."""
    day = today if today in active else today - timedelta(days=1)
    streak = 0
    while day in active:
        streak += 1
        day -= timedelta(days=1)
    return streak


def summarize(
    rows: list[dict[str, Any]],
    labs: dict[str, str],
    sims: Sims,
    *,
    days: int,
    today: date,
) -> dict[str, Any]:
    """The whole Progress page, for the last ``days`` BRAIN days (``0``: since the first Alpha).

    ``labs`` maps an Alpha id to its harness task name; ids it lacks are :data:`OUTSIDE`.
    """
    alphas = [judge(r) for r in rows]
    created = [a.created for a in alphas if a.created]
    first = min(created) if created else today
    start = first if days <= 0 else today - timedelta(days=days - 1)
    start = min(start, today)

    per_day: dict[date, Tally] = defaultdict(Tally)
    window, everything, last7, prev7 = Tally(), Tally(), Tally(), Tally()
    by_lab: dict[str, Tally] = defaultdict(Tally)
    by_scope: dict[tuple[str | None, int | None, str | None], Tally] = defaultdict(Tally)
    week = today - timedelta(days=6)
    week_before = week - timedelta(days=7)

    for a in alphas:
        if a.submitted:
            per_day[a.submitted].submitted += 1
            everything.submitted += 1
            if a.submitted >= start:
                window.submitted += 1
                by_scope[a.scope].submitted += 1
        if a.created is None:
            continue
        per_day[a.created].add(a.judged, a.sharpe)
        everything.add(a.judged, a.sharpe)
        if a.created >= week:
            last7.add(a.judged, a.sharpe)
        elif a.created >= week_before:
            prev7.add(a.judged, a.sharpe)
        if a.created >= start:
            window.add(a.judged, a.sharpe)
            by_lab[lab_of(labs[a.alpha_id]) if a.alpha_id in labs else OUTSIDE].add(
                a.judged, a.sharpe
            )
            by_scope[a.scope].add(a.judged, a.sharpe)

    daily: list[dict[str, Any]] = []
    passed_total = submitted_total = 0
    for offset in range((today - start).days + 1):
        day = start + timedelta(days=offset)
        tally = per_day.get(day, Tally())
        passed_total += tally.passed
        submitted_total += tally.submitted
        daily.append(
            {
                "day": day.isoformat(),
                **tally.wire(),
                "refused": tally.simulated - tally.passed - tally.pending,
                "passed_to_date": passed_total,
                "submitted_to_date": submitted_total,
                "sims_completed": sims.completed.get(day, 0),
                "sims_failed": sims.failed.get(day, 0),
            }
        )

    active = {day for day, tally in per_day.items() if tally.simulated}
    busiest = max(per_day.items(), key=lambda kv: kv[1].simulated, default=None)
    calendar_start = today - timedelta(days=CALENDAR_DAYS - 1)
    calendar = [
        {
            "day": (day := calendar_start + timedelta(days=offset)).isoformat(),
            "simulated": per_day[day].simulated if day in per_day else 0,
            "passed": per_day[day].passed if day in per_day else 0,
        }
        for offset in range(CALENDAR_DAYS)
    ]

    def ranked(groups: dict[Any, Tally]) -> list[tuple[Any, Tally]]:
        return sorted(groups.items(), key=lambda kv: (-kv[1].passed, -kv[1].simulated))

    return {
        "days": days,
        "start": start.isoformat(),
        "today": today.isoformat(),
        "first_day": first.isoformat() if created else None,
        "window": window.wire(),
        "all_time": everything.wire(),
        "last7": last7.wire(),
        "prev7": prev7.wire(),
        "active_days": sum(1 for d in active if d >= start),
        "streak": _streak(active, today),
        "busiest_day": (
            {"day": busiest[0].isoformat(), "simulated": busiest[1].simulated}
            if busiest and busiest[1].simulated
            else None
        ),
        "daily": daily,
        "calendar": calendar,
        "labs": [{"lab": lab, **tally.wire()} for lab, tally in ranked(by_lab)],
        "scopes": [
            {"region": region, "delay": delay, "universe": universe, **tally.wire()}
            for (region, delay, universe), tally in ranked(by_scope)
        ],
    }


if __name__ == "__main__":
    import json
    import sys

    passing = json.dumps([{"name": "LOW_SHARPE", "result": "PASS"}])
    failing = json.dumps([{"name": "LOW_SHARPE", "result": "FAIL"}])
    now = datetime(2026, 12, 20, 18, tzinfo=UTC)  # 13:00 in New York: still the 20th
    rows = [
        {"alpha_id": "a", "date_created": now, "sharpe": 1.6, "checks": passing},
        {"alpha_id": "b", "date_created": now, "sharpe": 0.4, "checks": failing},
        {
            "alpha_id": "c",
            "date_created": now - timedelta(days=1),
            "sharpe": 99.0,
            "checks": passing,
        },
        {
            "alpha_id": "d",
            "date_created": now - timedelta(days=2),
            "sharpe": 1.3,
            "checks": passing,
            "status": "ACTIVE",
            "date_submitted": now,
        },
        {
            "alpha_id": "e",
            "date_created": datetime(2026, 12, 21, 2, tzinfo=UTC),
            "sharpe": 1.0,
            "checks": passing,
        },  # 21:00 on the 20th in New York
    ]
    out = summarize(rows, {"a": "search-26122"}, Sims(), days=3, today=date(2026, 12, 20))
    by_day = {d["day"]: d for d in out["daily"]}
    checks = {
        "the window holds three days": len(out["daily"]) == 3,
        "late UTC counts on BRAIN's day": by_day["2026-12-20"]["simulated"] == 3,
        "an implausible Sharpe is no pass": by_day["2026-12-19"]["passed"] == 0,
        "an implausible Sharpe is not the best": out["window"]["best_sharpe"] == 1.6,
        "a submission counts on its own day": by_day["2026-12-20"]["submitted"] == 1,
        "passes accumulate": out["daily"][-1]["passed_to_date"] == 3,
        "three active days in a row": out["streak"] == 3,
        "labs come off task names": {lab["lab"] for lab in out["labs"]} == {"search", OUTSIDE},
        "the calendar spans 53 weeks": len(out["calendar"]) == CALENDAR_DAYS,
    }
    if failed := [name for name, ok in checks.items() if not ok]:
        raise SystemExit(f"progress self-check failed: {'; '.join(failed)}")
    sys.stdout.write(f"{len(checks)} cases as expected\n")
