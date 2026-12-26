"""Progress: the research day by day, from what is stored. Never asks BRAIN, so it is free."""

import asyncio
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from ..brain.filters import PLATFORM_TZ
from ..db.models import SimulationRecord, utcnow
from ..schemas import Out
from ..vault.progress import CALENDAR_DAYS, count_sims, summarize
from .deps import State

router = APIRouter(prefix="/api/progress", tags=["progress"])


class ProgressTally(Out):
    simulated: int
    passed: int
    pending: int
    submitted: int
    best_sharpe: float | None
    yield_rate: float | None


class ProgressDay(ProgressTally):
    day: str
    refused: int
    passed_to_date: int
    submitted_to_date: int
    sims_completed: int
    sims_failed: int


class CalendarDay(Out):
    day: str
    simulated: int
    passed: int


class BusiestDay(Out):
    day: str
    simulated: int


class LabProgress(ProgressTally):
    lab: str


class ScopeProgress(ProgressTally):
    region: str | None
    delay: int | None
    universe: str | None


class Progress(Out):
    days: int
    start: str
    today: str
    first_day: str | None
    window: ProgressTally
    all_time: ProgressTally
    last7: ProgressTally
    prev7: ProgressTally
    active_days: int
    streak: int
    busiest_day: BusiestDay | None
    daily: list[ProgressDay]
    calendar: list[CalendarDay]
    labs: list[LabProgress]
    scopes: list[ScopeProgress]


Days = Annotated[
    int, Query(ge=0, le=3650, description="BRAIN days to show, ending today; 0 for all of them.")
]


@router.get("")
async def progress(state: State, days: Days = 90) -> Progress:
    """Alphas simulated, passed and submitted per day, with totals, lab and scope breakdowns
    and a year of activity. Read from the vault and the engine's records only."""
    rows = await state.alphas.catalog.query(
        """
        SELECT alpha_id, date_created, date_submitted, status, sharpe, checks, simulation_mode,
               region, delay, universe
        FROM alpha
        WHERE date_created IS NOT NULL OR date_submitted IS NOT NULL
        """
    )
    since = utcnow() - timedelta(days=max(days, CALENDAR_DAYS) + 1)
    async with state.db.session() as session:
        tasks = (
            await session.execute(
                select(SimulationRecord.alpha_id, SimulationRecord.task).where(
                    SimulationRecord.alpha_id.is_not(None)
                )
            )
        ).all()
        finished = (
            await session.execute(
                select(SimulationRecord.finished_at, SimulationRecord.status).where(
                    SimulationRecord.is_batch.is_(False),
                    SimulationRecord.finished_at >= since,
                )
            )
        ).all()
    labs = {str(alpha_id): str(task) for alpha_id, task in tasks}
    sims = count_sims([(at, str(status)) for at, status in finished])
    today = datetime.now(PLATFORM_TZ).date()
    return Progress.model_validate(
        await asyncio.to_thread(summarize, rows, labs, sims, days=days, today=today)
    )
