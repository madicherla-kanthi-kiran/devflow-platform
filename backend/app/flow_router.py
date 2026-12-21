"""HTTP surface for the scheduling / flow-forecast engine.

Stateless by design: the caller sends the board snapshot it already has
(tasks, blocker edges, optional WIP limits and throughput history) and
gets back the critical path, slack windows, ready/blocked sets, WIP
violations and a Monte Carlo finish forecast. Nothing is persisted, so
the endpoint can be called on every board render without side effects.

Wire it into the application with::

    from app.flow_router import router as flow_router
    app.include_router(flow_router)

Invalid graphs (cycles, unknown blockers, duplicate ids, negative
estimates) return 422 with the engine's message instead of a 500.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.scheduling import (
    ScheduleError,
    TaskNode,
    cycle_time_percentiles,
    schedule_summary,
)

router = APIRouter(prefix="/api/flow", tags=["flow"])


class TaskIn(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    title: str = Field(default="", max_length=300)
    estimate_hours: float = Field(default=0.0, ge=0)
    status: str = Field(default="todo", max_length=64)
    depends_on: list[str] = Field(default_factory=list, max_length=200)


class ScheduleIn(BaseModel):
    tasks: list[TaskIn] = Field(max_length=5000)
    wip_limits: dict[str, int] = Field(default_factory=dict)
    weekly_throughput: list[int] | None = Field(default=None, max_length=260)


class CycleTimeIn(BaseModel):
    durations_hours: list[float] = Field(min_length=1, max_length=100_000)


@router.post("/schedule")
def post_schedule(payload: ScheduleIn) -> dict:
    """Critical path, slack, ready/blocked, WIP and forecast for a board."""
    tasks = [
        TaskNode(
            id=t.id,
            title=t.title,
            estimate_hours=t.estimate_hours,
            status=t.status,
            depends_on=tuple(t.depends_on),
        )
        for t in payload.tasks
    ]
    try:
        return schedule_summary(
            tasks,
            wip_limits=payload.wip_limits,
            weekly_throughput=payload.weekly_throughput,
        )
    except ScheduleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/cycle-time")
def post_cycle_time(payload: CycleTimeIn) -> dict:
    """p50/p85/p95 cycle-time percentiles for finished items."""
    try:
        return cycle_time_percentiles(payload.durations_hours)
    except ScheduleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
