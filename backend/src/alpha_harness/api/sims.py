"""Simulations and their resulting alphas."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..brain.schemas import SimulationRequest
from ..db.models import SimulationRecord, Study, StudyStatus
from ..engine.lifecycle import serialise
from ..engine.slots import MANUAL_TASK
from ..labs import scheduler
from ..labs.params import TASK_SAMPLERS
from ..schemas import (
    CancelResult,
    DropResult,
    EngineStatus,
    Out,
    SimulationRow,
)
from .deps import State

router = APIRouter(prefix="/api", tags=["simulations"])

SCRIPT_BATCH = 500


class ScriptSimulations(BaseModel):
    requests: list[SimulationRequest] = Field(min_length=1, max_length=SCRIPT_BATCH)


class QueuedOutcome(Out):
    index: int
    record_id: int
    status: str
    alpha_id: str | None


class QueuedSimulations(Out):
    queued: list[int]
    outcomes: list[QueuedOutcome]


@router.post("/simulations", status_code=201)
async def queue_simulations(body: ScriptSimulations, state: State) -> QueuedSimulations:
    """Queue simulations a script sends (the research pipeline in ~/worldquant), so one engine
    runs everything in one queue: under the manual task, exactly as sent (never Quick mode).

    One outcome per request, in order. ``recordId`` follows it through
    ``GET /api/simulations/records``; an identical Alpha simulated before comes back at once as
    ``SKIPPED`` with its ``alphaId``, spending nothing.
    """
    found = await state.engine.enqueue(body.requests, task=MANUAL_TASK, as_sent=True)
    return QueuedSimulations.model_validate(found)


@router.get("/simulations/records")
async def records(
    state: State, ids: Annotated[list[int], Query(min_length=1, max_length=SCRIPT_BATCH)]
) -> list[SimulationRow]:
    """These simulation records as they stand now, in the order asked; unknown ids left out."""
    async with state.db.session() as session:
        rows = {
            r.id: r
            for r in await session.scalars(
                select(SimulationRecord).where(SimulationRecord.id.in_(ids))
            )
        }
        return [SimulationRow.model_validate(serialise(rows[i])) for i in ids if i in rows]


@router.get("/simulations/engine")
async def engine_status(state: State) -> EngineStatus:
    """Slot occupancy, queue depth and task quotas — what the matrix header shows."""
    return EngineStatus.model_validate(await state.engine.status())


@router.delete("/simulations/queue")
async def drop_queue(state: State, task: str | None = None) -> DropResult:
    """Pause the tasks whose simulations are queued, and drop queued work no task owns.

    Paused rather than only emptied: a running task queues the same work again at once. Its
    simulations wait for it to run again; nothing queued was sent, so nothing was spent.
    """
    statement = select(Study.id).where(
        Study.sampler.in_(TASK_SAMPLERS),
        Study.status.in_([StudyStatus.RUNNING, StudyStatus.QUEUED]),
    )
    if task is not None:
        statement = statement.where(Study.task == task)
    async with state.db.session() as session:
        owners = list((await session.scalars(statement)).all())
    dropped = 0
    for study_id in owners:
        dropped += await scheduler.pause(state.optimizer, study_id) or 0
    return DropResult(dropped=dropped + await state.engine.drop_queued(task))


@router.get("/simulations/active")
async def active(state: State) -> list[SimulationRow]:
    """Everything currently pending or running — what the matrix renders."""
    return [SimulationRow.model_validate(serialise(r)) for r in await state.tracker.active()]


@router.post("/simulations/{record_id}/cancel")
async def cancel(record_id: int, state: State, force: bool = False) -> CancelResult:
    """Cancel a running simulation.

    Uses the stored platform id — the reason that id is written to disk before the
    submission request is even sent. ``force`` is the second press, after BRAIN refused:
    the row ends here anyway, so its core is freed.
    """
    record = await state.tracker.get(record_id)
    if record is None:
        raise HTTPException(404, "No such simulation")

    acknowledged = await state.tracker.cancel(record_id, force=force)
    updated = await state.tracker.get(record_id)
    return CancelResult(
        acknowledged=acknowledged,
        simulation=SimulationRow.model_validate(serialise(updated)) if updated else None,
    )
