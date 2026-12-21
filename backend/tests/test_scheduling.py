"""Tests for the dependency scheduling / flow forecast engine.

The graph used by most tests:

    design(4h) -> api(8h) --+
         |                   +-> launch(2h)
         +-> ui(6h) ---------+

Critical path is design -> api -> launch = 14h; ui has 2h of slack.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.flow_router import router as flow_router
from app.scheduling import (
    ScheduleError,
    TaskNode,
    blocked_by,
    critical_path,
    cycle_time_percentiles,
    percentile,
    ready_tasks,
    schedule,
    schedule_summary,
    throughput_forecast,
    topological_order,
    validate_graph,
    wip_violations,
)


def board() -> list[TaskNode]:
    return [
        TaskNode("design", estimate_hours=4),
        TaskNode("api", estimate_hours=8, depends_on=("design",)),
        TaskNode("ui", estimate_hours=6, depends_on=("design",)),
        TaskNode("launch", estimate_hours=2, depends_on=("api", "ui")),
    ]


# --- validation -----------------------------------------------------------

def test_duplicate_ids_rejected():
    with pytest.raises(ScheduleError, match="duplicate"):
        validate_graph([TaskNode("a"), TaskNode("a")])


def test_unknown_dependency_rejected():
    with pytest.raises(ScheduleError, match="unknown task"):
        validate_graph([TaskNode("a", depends_on=("ghost",))])


def test_self_dependency_rejected():
    with pytest.raises(ScheduleError, match="itself"):
        validate_graph([TaskNode("a", depends_on=("a",))])


def test_negative_estimate_rejected():
    with pytest.raises(ScheduleError, match="invalid estimate"):
        validate_graph([TaskNode("a", estimate_hours=-1)])


def test_cycle_reported_with_path():
    tasks = [
        TaskNode("a", depends_on=("c",)),
        TaskNode("b", depends_on=("a",)),
        TaskNode("c", depends_on=("b",)),
    ]
    with pytest.raises(ScheduleError, match="cycle: a -> c -> b -> a"):
        validate_graph(tasks)


def test_empty_board_is_valid():
    result = schedule([])
    assert result.order == ()
    assert result.critical_path == ()
    assert result.project_hours == 0


# --- ordering and critical path ------------------------------------------

def test_topological_order_respects_blockers():
    order = topological_order(board())
    assert order.index("design") < order.index("api")
    assert order.index("design") < order.index("ui")
    assert order[-1] == "launch"


def test_topological_order_is_deterministic():
    tasks = [TaskNode("z"), TaskNode("m"), TaskNode("a")]
    assert topological_order(tasks) == ("a", "m", "z")
    assert topological_order(list(reversed(tasks))) == ("a", "m", "z")


def test_critical_path_and_total_hours():
    path, hours = critical_path(board())
    assert path == ("design", "api", "launch")
    assert hours == 14


def test_slack_for_non_critical_task():
    windows = schedule(board()).windows
    assert windows["ui"].slack_hours == 2
    assert windows["ui"].on_critical_path is False
    assert windows["api"].slack_hours == 0
    assert windows["api"].on_critical_path is True


def test_earliest_and_latest_windows():
    windows = schedule(board()).windows
    assert (windows["api"].earliest_start, windows["api"].earliest_finish) == (4, 12)
    assert (windows["launch"].earliest_start, windows["launch"].earliest_finish) == (12, 14)
    assert (windows["ui"].latest_start, windows["ui"].latest_finish) == (6, 12)


def test_diamond_dependency_picks_longer_branch():
    tasks = [
        TaskNode("start", estimate_hours=1),
        TaskNode("short", estimate_hours=1, depends_on=("start",)),
        TaskNode("long", estimate_hours=5, depends_on=("start",)),
        TaskNode("end", estimate_hours=1, depends_on=("short", "long")),
    ]
    path, hours = critical_path(tasks)
    assert path == ("start", "long", "end")
    assert hours == 7


def test_duplicate_edges_do_not_break_ordering():
    tasks = [TaskNode("a"), TaskNode("b", depends_on=("a", "a"))]
    assert topological_order(tasks) == ("a", "b")


# --- ready / blocked / WIP -------------------------------------------------

def test_ready_tasks_when_blocker_done():
    tasks = board()
    tasks[0] = TaskNode("design", estimate_hours=0, status="done")
    assert ready_tasks(tasks) == ("api", "ui")


def test_blocked_by_lists_open_blockers_only():
    tasks = board()
    tasks[0] = TaskNode("design", estimate_hours=0, status="done")
    assert blocked_by(tasks) == {"launch": ("api", "ui")}


def test_wip_violations_report_overage():
    tasks = [TaskNode(str(i), status="doing") for i in range(5)]
    tasks.append(TaskNode("x", status="review"))
    assert wip_violations(tasks, {"doing": 3, "review": 2}) == {
        "doing": {"count": 5, "limit": 3, "over_by": 2}
    }


def test_wip_limits_are_case_insensitive_and_validated():
    tasks = [TaskNode("a", status="Doing"), TaskNode("b", status="DOING")]
    assert wip_violations(tasks, {"doing": 1})["doing"]["count"] == 2
    with pytest.raises(ScheduleError, match="must not be negative"):
        wip_violations(tasks, {"doing": -1})


# --- percentiles and forecast ---------------------------------------------

def test_percentile_linear_interpolation():
    assert percentile([0, 10], 50) == 5
    assert percentile([1, 2, 3, 4], 85) == pytest.approx(3.55)
    assert percentile([7], 95) == 7
    with pytest.raises(ScheduleError):
        percentile([], 50)
    with pytest.raises(ScheduleError):
        percentile([1], 101)


def test_cycle_time_percentiles():
    result = cycle_time_percentiles([2, 4, 6, 8, 40])
    assert result["count"] == 5
    assert result["p50_hours"] == 6
    assert result["p85_hours"] == pytest.approx(20.8)
    with pytest.raises(ScheduleError):
        cycle_time_percentiles([-1])


def test_forecast_constant_throughput_is_exact():
    forecast = throughput_forecast(20, [5, 5, 5], trials=200)
    assert (forecast.p50_weeks, forecast.p85_weeks, forecast.p95_weeks) == (4, 4, 4)
    assert forecast.mean_weeks == 4


def test_forecast_is_seeded_and_ordered():
    first = throughput_forecast(30, [2, 4, 6, 8], trials=2000, seed=7)
    second = throughput_forecast(30, [2, 4, 6, 8], trials=2000, seed=7)
    assert first == second
    assert first.p50_weeks <= first.p85_weeks <= first.p95_weeks
    # Mean throughput is 5/week, so 30 items should centre near 6 weeks.
    assert 5 <= first.p50_weeks <= 7


def test_forecast_edge_cases():
    assert throughput_forecast(0, [3]).p85_weeks == 0
    with pytest.raises(ScheduleError, match="zero every week"):
        throughput_forecast(5, [0, 0])
    with pytest.raises(ScheduleError, match="must not be empty"):
        throughput_forecast(5, [])
    with pytest.raises(ScheduleError):
        throughput_forecast(-1, [3])


# --- summary and HTTP surface ----------------------------------------------

def test_schedule_summary_shape():
    summary = schedule_summary(
        board(), wip_limits={"todo": 3}, weekly_throughput=[2, 3]
    )
    assert summary["critical_path"] == ["design", "api", "launch"]
    assert summary["project_hours"] == 14
    assert summary["remaining_items"] == 4
    assert summary["wip_violations"]["todo"]["over_by"] == 1
    assert summary["forecast"]["p85_weeks"] >= summary["forecast"]["p50_weeks"]
    assert summary["windows"]["ui"]["slack_hours"] == 2


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(flow_router)
    return TestClient(app)


def test_flow_schedule_endpoint():
    response = make_client().post(
        "/api/flow/schedule",
        json={
            "tasks": [
                {"id": "design", "estimate_hours": 4},
                {"id": "api", "estimate_hours": 8, "depends_on": ["design"]},
                {"id": "ui", "estimate_hours": 6, "depends_on": ["design"]},
                {"id": "launch", "estimate_hours": 2, "depends_on": ["api", "ui"]},
            ],
            "weekly_throughput": [2, 3, 4],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["critical_path"] == ["design", "api", "launch"]
    assert body["forecast"]["remaining_items"] == 4


def test_flow_schedule_endpoint_rejects_cycle_with_422():
    response = make_client().post(
        "/api/flow/schedule",
        json={
            "tasks": [
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ]
        },
    )
    assert response.status_code == 422
    assert "cycle" in response.json()["detail"]


def test_flow_cycle_time_endpoint():
    client = make_client()
    ok = client.post("/api/flow/cycle-time", json={"durations_hours": [2, 4, 6]})
    assert ok.status_code == 200
    assert ok.json()["p50_hours"] == 4
    bad = client.post("/api/flow/cycle-time", json={"durations_hours": []})
    assert bad.status_code == 422


def test_long_chain_does_not_overflow_the_stack():
    tasks = [TaskNode("t0000", estimate_hours=1)]
    for i in range(1, 3000):
        tasks.append(
            TaskNode(f"t{i:04d}", estimate_hours=1, depends_on=(f"t{i - 1:04d}",))
        )
    path, hours = critical_path(tasks)
    assert hours == 3000
    assert path[0] == "t0000" and path[-1] == "t2999"
