"""Dependency scheduling and flow forecasting for DevFlow boards.

Pure, dependency-free domain logic: given the tasks on a board and the
"blocked by" edges between them, this module answers the questions a
delivery team actually asks:

- In what order can work start?            -> topological_order()
- What chain of tasks sets the finish date? -> critical_path()
- How much slack does every other task have? -> schedule() (CPM)
- What can start right now?                 -> ready_tasks()
- Which columns are over their WIP limit?   -> wip_violations()
- How long do finished items usually take?  -> cycle_time_percentiles()
- When will the remaining backlog finish?   -> throughput_forecast()

All functions are deterministic. The forecast uses a seeded Monte Carlo
resample of historical weekly throughput, so the same inputs always give
the same answer and results are reproducible in tests and reports.

Complexity: validation, ordering and CPM are O(V + E). The forecast is
O(trials * expected_weeks).
"""

from __future__ import annotations

import heapq
import random
from dataclasses import dataclass
from math import ceil, isfinite

__all__ = [
    "ScheduleError",
    "TaskNode",
    "TaskWindow",
    "Schedule",
    "Forecast",
    "validate_graph",
    "topological_order",
    "schedule",
    "critical_path",
    "ready_tasks",
    "blocked_by",
    "wip_violations",
    "percentile",
    "cycle_time_percentiles",
    "throughput_forecast",
    "schedule_summary",
]

DONE_STATUSES = frozenset({"done", "completed", "closed"})


class ScheduleError(ValueError):
    """Raised when a task graph cannot be scheduled."""


@dataclass(frozen=True)
class TaskNode:
    """One unit of work on a board.

    ``depends_on`` holds the ids of tasks that must finish before this
    task can start (its blockers). ``estimate_hours`` is the remaining
    effort; finished tasks should carry 0.
    """

    id: str
    title: str = ""
    estimate_hours: float = 0.0
    status: str = "todo"
    depends_on: tuple[str, ...] = ()

    @property
    def is_done(self) -> bool:
        return self.status.lower() in DONE_STATUSES


@dataclass(frozen=True)
class TaskWindow:
    """CPM window for one task, in hours from project start."""

    id: str
    earliest_start: float
    earliest_finish: float
    latest_start: float
    latest_finish: float
    slack_hours: float
    on_critical_path: bool


@dataclass(frozen=True)
class Schedule:
    order: tuple[str, ...]
    windows: dict[str, TaskWindow]
    critical_path: tuple[str, ...]
    project_hours: float


@dataclass(frozen=True)
class Forecast:
    remaining_items: int
    trials: int
    p50_weeks: int
    p85_weeks: int
    p95_weeks: int
    mean_weeks: float


def _index(tasks: list[TaskNode]) -> dict[str, TaskNode]:
    by_id: dict[str, TaskNode] = {}
    for task in tasks:
        if not task.id or not task.id.strip():
            raise ScheduleError("task id must not be empty")
        if task.id in by_id:
            raise ScheduleError(f"duplicate task id: {task.id!r}")
        if not isfinite(task.estimate_hours) or task.estimate_hours < 0:
            raise ScheduleError(
                f"task {task.id!r} has an invalid estimate: {task.estimate_hours!r}"
            )
        by_id[task.id] = task
    for task in tasks:
        for dep in task.depends_on:
            if dep == task.id:
                raise ScheduleError(f"task {task.id!r} depends on itself")
            if dep not in by_id:
                raise ScheduleError(
                    f"task {task.id!r} depends on unknown task {dep!r}"
                )
    return by_id


def _find_cycle(by_id: dict[str, TaskNode]) -> list[str] | None:
    """Return one dependency cycle as a path, or None if acyclic.

    Iterative DFS so long dependency chains cannot exhaust the Python
    call stack.
    """
    WHITE, GREY, BLACK = 0, 1, 2
    colour = {tid: WHITE for tid in by_id}
    for root in sorted(by_id):
        if colour[root] != WHITE:
            continue
        # Stack entries are (task id, iterator over its blockers); the
        # parallel path list mirrors the grey nodes for cycle reporting.
        path = [root]
        colour[root] = GREY
        stack = [(root, iter(sorted(by_id[root].depends_on)))]
        while stack:
            tid, deps = stack[-1]
            advanced = False
            for dep in deps:
                if colour[dep] == GREY:
                    return path[path.index(dep):] + [dep]
                if colour[dep] == WHITE:
                    colour[dep] = GREY
                    path.append(dep)
                    stack.append((dep, iter(sorted(by_id[dep].depends_on))))
                    advanced = True
                    break
            if not advanced:
                colour[tid] = BLACK
                stack.pop()
                path.pop()
    return None


def validate_graph(tasks: list[TaskNode]) -> dict[str, TaskNode]:
    """Validate ids, estimates, references and acyclicity.

    Returns the id -> task index so callers do not rebuild it.
    """
    by_id = _index(tasks)
    cycle = _find_cycle(by_id)
    if cycle:
        raise ScheduleError("dependency cycle: " + " -> ".join(cycle))
    return by_id


def topological_order(tasks: list[TaskNode]) -> tuple[str, ...]:
    """Deterministic Kahn ordering: blockers before the tasks they block.

    Ready tasks are emitted in id order so equal graphs always produce
    equal schedules (stable diffs, stable tests).
    """
    by_id = validate_graph(tasks)
    indegree = {tid: len(set(t.depends_on)) for tid, t in by_id.items()}
    dependents: dict[str, list[str]] = {tid: [] for tid in by_id}
    for task in tasks:
        for dep in set(task.depends_on):
            dependents[dep].append(task.id)

    ready = [tid for tid, deg in indegree.items() if deg == 0]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        tid = heapq.heappop(ready)
        order.append(tid)
        for nxt in dependents[tid]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heapq.heappush(ready, nxt)
    return tuple(order)


def schedule(tasks: list[TaskNode]) -> Schedule:
    """Critical-path method: earliest/latest windows and slack per task."""
    by_id = validate_graph(tasks)
    order = topological_order(tasks)

    earliest_start: dict[str, float] = {}
    earliest_finish: dict[str, float] = {}
    predecessor: dict[str, str | None] = {}
    for tid in order:
        task = by_id[tid]
        deps = sorted(set(task.depends_on))
        if deps:
            # The binding blocker is the one finishing last; id order
            # breaks ties so the reported path is deterministic.
            binding = max(deps, key=lambda d: (earliest_finish[d], d))
            earliest_start[tid] = earliest_finish[binding]
            predecessor[tid] = binding
        else:
            earliest_start[tid] = 0.0
            predecessor[tid] = None
        earliest_finish[tid] = earliest_start[tid] + task.estimate_hours

    project_hours = max(earliest_finish.values(), default=0.0)

    dependents: dict[str, list[str]] = {tid: [] for tid in by_id}
    for task in tasks:
        for dep in set(task.depends_on):
            dependents[dep].append(task.id)

    latest_finish: dict[str, float] = {}
    latest_start: dict[str, float] = {}
    for tid in reversed(order):
        if dependents[tid]:
            latest_finish[tid] = min(latest_start[n] for n in dependents[tid])
        else:
            latest_finish[tid] = project_hours
        latest_start[tid] = latest_finish[tid] - by_id[tid].estimate_hours

    windows: dict[str, TaskWindow] = {}
    for tid in order:
        slack = latest_start[tid] - earliest_start[tid]
        windows[tid] = TaskWindow(
            id=tid,
            earliest_start=earliest_start[tid],
            earliest_finish=earliest_finish[tid],
            latest_start=latest_start[tid],
            latest_finish=latest_finish[tid],
            slack_hours=slack,
            on_critical_path=abs(slack) < 1e-9,
        )

    path: list[str] = []
    if order:
        end = max(order, key=lambda t: (earliest_finish[t], t))
        cursor: str | None = end
        while cursor is not None:
            path.append(cursor)
            cursor = predecessor[cursor]
        path.reverse()
        # Zero-estimate milestones at the head add no information when a
        # real chain follows them; keep them only if they are the chain.
        while len(path) > 1 and by_id[path[0]].estimate_hours == 0:
            path.pop(0)

    return Schedule(
        order=order,
        windows=windows,
        critical_path=tuple(path),
        project_hours=project_hours,
    )


def critical_path(tasks: list[TaskNode]) -> tuple[tuple[str, ...], float]:
    """Return (task ids on the longest chain, total hours of that chain)."""
    result = schedule(tasks)
    return result.critical_path, result.project_hours


def ready_tasks(tasks: list[TaskNode]) -> tuple[str, ...]:
    """Unfinished tasks whose blockers are all done, in id order."""
    by_id = validate_graph(tasks)
    ready = [
        task.id
        for task in tasks
        if not task.is_done
        and all(by_id[dep].is_done for dep in task.depends_on)
    ]
    return tuple(sorted(ready))


def blocked_by(tasks: list[TaskNode]) -> dict[str, tuple[str, ...]]:
    """Map each unfinished task to its unfinished blockers (only if any)."""
    by_id = validate_graph(tasks)
    blocked: dict[str, tuple[str, ...]] = {}
    for task in tasks:
        if task.is_done:
            continue
        open_blockers = tuple(
            sorted(dep for dep in set(task.depends_on) if not by_id[dep].is_done)
        )
        if open_blockers:
            blocked[task.id] = open_blockers
    return blocked


def wip_violations(
    tasks: list[TaskNode], limits: dict[str, int]
) -> dict[str, dict[str, int]]:
    """Columns over their work-in-progress limit.

    Returns ``{status: {"count": n, "limit": m, "over_by": n - m}}`` for
    every limited status that is exceeded; empty when the board is within
    its limits. Statuses match case-insensitively.
    """
    for status, limit in limits.items():
        if limit < 0:
            raise ScheduleError(f"WIP limit for {status!r} must not be negative")
    counts: dict[str, int] = {}
    for task in tasks:
        key = task.status.lower()
        counts[key] = counts.get(key, 0) + 1
    violations: dict[str, dict[str, int]] = {}
    for status, limit in limits.items():
        count = counts.get(status.lower(), 0)
        if count > limit:
            violations[status.lower()] = {
                "count": count,
                "limit": limit,
                "over_by": count - limit,
            }
    return violations


def percentile(values: list[float], pct: float) -> float:
    """Linear-interpolation percentile (the numpy 'linear' method)."""
    if not values:
        raise ScheduleError("percentile needs at least one value")
    if not 0 <= pct <= 100:
        raise ScheduleError(f"percentile must be within 0..100, got {pct}")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    fraction = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * fraction


def cycle_time_percentiles(durations_hours: list[float]) -> dict[str, float]:
    """p50/p85/p95 of finished-item cycle times, in hours.

    p85 is the number teams usually quote as a service-level expectation:
    85% of items finished within that time.
    """
    if any((not isfinite(d)) or d < 0 for d in durations_hours):
        raise ScheduleError("cycle times must be finite and non-negative")
    return {
        "count": float(len(durations_hours)),
        "p50_hours": percentile(durations_hours, 50),
        "p85_hours": percentile(durations_hours, 85),
        "p95_hours": percentile(durations_hours, 95),
    }


def throughput_forecast(
    remaining_items: int,
    weekly_throughput: list[int],
    *,
    trials: int = 10_000,
    seed: int = 42,
) -> Forecast:
    """Monte Carlo finish forecast from historical weekly throughput.

    Each trial repeatedly draws one historical week (with replacement)
    until the remaining items are done, then records how many weeks it
    took. The p50/p85/p95 of those trials are reported, so a team can say
    "85% likely done within N weeks" instead of quoting one date.

    The RNG is seeded, so identical inputs give identical forecasts.
    """
    if remaining_items < 0:
        raise ScheduleError("remaining_items must not be negative")
    if trials < 1:
        raise ScheduleError("trials must be at least 1")
    if not weekly_throughput:
        raise ScheduleError("weekly_throughput history must not be empty")
    if any(w < 0 for w in weekly_throughput):
        raise ScheduleError("weekly throughput values must not be negative")
    if remaining_items == 0:
        return Forecast(0, trials, 0, 0, 0, 0.0)
    if max(weekly_throughput) == 0:
        raise ScheduleError(
            "cannot forecast: historical throughput is zero every week"
        )

    rng = random.Random(seed)
    weeks_needed: list[int] = []
    for _ in range(trials):
        done = 0
        weeks = 0
        while done < remaining_items:
            done += rng.choice(weekly_throughput)
            weeks += 1
        weeks_needed.append(weeks)

    return Forecast(
        remaining_items=remaining_items,
        trials=trials,
        p50_weeks=ceil(percentile([float(w) for w in weeks_needed], 50)),
        p85_weeks=ceil(percentile([float(w) for w in weeks_needed], 85)),
        p95_weeks=ceil(percentile([float(w) for w in weeks_needed], 95)),
        mean_weeks=sum(weeks_needed) / len(weeks_needed),
    )


def schedule_summary(
    tasks: list[TaskNode],
    *,
    wip_limits: dict[str, int] | None = None,
    weekly_throughput: list[int] | None = None,
) -> dict:
    """One JSON-ready summary combining every view above.

    This is the payload the flow router returns, kept here so the shape
    can be unit-tested without HTTP.
    """
    result = schedule(tasks)
    remaining = sum(1 for t in tasks if not t.is_done)
    summary: dict = {
        "order": list(result.order),
        "critical_path": list(result.critical_path),
        "project_hours": result.project_hours,
        "ready": list(ready_tasks(tasks)),
        "blocked_by": {k: list(v) for k, v in blocked_by(tasks).items()},
        "windows": {
            tid: {
                "earliest_start": w.earliest_start,
                "earliest_finish": w.earliest_finish,
                "latest_start": w.latest_start,
                "latest_finish": w.latest_finish,
                "slack_hours": w.slack_hours,
                "on_critical_path": w.on_critical_path,
            }
            for tid, w in result.windows.items()
        },
        "remaining_items": remaining,
        "wip_violations": wip_violations(tasks, wip_limits or {}),
        "forecast": None,
    }
    if weekly_throughput:
        forecast = throughput_forecast(remaining, weekly_throughput)
        summary["forecast"] = {
            "remaining_items": forecast.remaining_items,
            "trials": forecast.trials,
            "p50_weeks": forecast.p50_weeks,
            "p85_weeks": forecast.p85_weeks,
            "p95_weeks": forecast.p95_weeks,
            "mean_weeks": round(forecast.mean_weeks, 3),
        }
    return summary
