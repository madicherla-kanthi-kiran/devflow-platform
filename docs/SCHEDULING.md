# Scheduling and Flow Forecasting

DevFlow boards already track tasks, statuses and velocity. This engine
(`backend/app/scheduling.py`) adds the dependency layer on top: given
"blocked by" edges between tasks, it computes what can start, what sets
the finish date, and when the remaining work is likely to land.

It is pure domain logic with no database or framework imports, so it can
be unit-tested in isolation and reused from a router, a CLI or a report
job. `backend/app/flow_router.py` exposes it over HTTP.

## What it computes

| Question | Function | Method |
| --- | --- | --- |
| Valid graph? | `validate_graph` | duplicate/unknown/self-edge checks, iterative-DFS cycle detection with the cycle path in the error |
| Start order | `topological_order` | Kahn's algorithm with a heap, so ordering is deterministic |
| Finish date driver | `critical_path` / `schedule` | critical-path method: forward pass for earliest windows, backward pass for latest windows and slack |
| Startable now | `ready_tasks`, `blocked_by` | unfinished tasks whose blockers are all done |
| Column overload | `wip_violations` | per-status counts against configured WIP limits |
| Typical cycle time | `cycle_time_percentiles` | p50/p85/p95 with linear interpolation |
| Finish forecast | `throughput_forecast` | seeded Monte Carlo resampling of historical weekly throughput |

Complexity is O(V + E) for validation, ordering and CPM. The forecast is
O(trials × expected weeks). Cycle detection is iterative, so a
3,000-task dependency chain schedules without touching the call stack
(covered by a test).

## Why a forecast range instead of one date

A single date from average velocity hides variance: a team finishing
2, 3, 3, 4, 2, 5 items a week does not reliably finish 4 items in one
week. The Monte Carlo forecast resamples real historical weeks and
reports p50/p85/p95 finish weeks, so the team can commit to the p85
number and treat p50 as the stretch. The RNG is seeded, so identical
inputs always produce identical forecasts — reports stay reproducible.

## HTTP API

Mount the router in the application:

```python
from app.flow_router import router as flow_router

app.include_router(flow_router)
```

`POST /api/flow/schedule` takes a board snapshot and returns the full
summary. Nothing is persisted, so it is safe to call on every render.

```bash
curl -X POST localhost:8000/api/flow/schedule \
  -H 'Content-Type: application/json' \
  -d '{
    "tasks": [
      {"id": "design", "estimate_hours": 0, "status": "done"},
      {"id": "api", "estimate_hours": 8, "status": "doing",
       "depends_on": ["design"]},
      {"id": "ui", "estimate_hours": 6, "status": "doing",
       "depends_on": ["design"]},
      {"id": "launch", "estimate_hours": 2, "depends_on": ["api", "ui"]}
    ],
    "wip_limits": {"doing": 2},
    "weekly_throughput": [2, 3, 3, 4, 2, 5]
  }'
```

Response (abridged):

```json
{
  "order": ["design", "api", "ui", "launch"],
  "critical_path": ["api", "launch"],
  "project_hours": 10.0,
  "ready": ["api", "ui"],
  "blocked_by": {"launch": ["api", "ui"]},
  "windows": {"ui": {"slack_hours": 2.0, "on_critical_path": false}},
  "remaining_items": 3,
  "wip_violations": {},
  "forecast": {"p50_weeks": 1, "p85_weeks": 2, "p95_weeks": 2}
}
```

Invalid graphs — cycles, unknown blockers, duplicate ids, negative
estimates — return `422` with a message naming the problem, for example
`dependency cycle: a -> b -> a`.

`POST /api/flow/cycle-time` takes `{"durations_hours": [...]}` for
finished items and returns p50/p85/p95 cycle times.

## Try it without a server

```bash
PYTHONPATH=backend python examples/scheduling_demo.py
python scripts/benchmark_scheduling.py
cd backend && pytest tests/test_scheduling.py -v
```

## Design notes

- **Determinism first.** Ties in ordering and in the critical path break
  by task id, and the forecast is seeded. Equal inputs give byte-equal
  outputs, which keeps tests and board diffs stable.
- **Estimates are remaining hours.** Finished tasks should carry
  `estimate_hours: 0`; the engine does not second-guess status/estimate
  combinations beyond rejecting negative or non-finite values.
- **Limits are explicit.** The router caps payload sizes (5,000 tasks,
  200 blockers per task) so a malformed client cannot turn a render-time
  call into a denial of service.
