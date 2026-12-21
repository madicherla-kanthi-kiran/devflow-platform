"""Runnable demo of the scheduling / flow-forecast engine.

Usage (from the repository root):

    PYTHONPATH=backend python examples/scheduling_demo.py

It schedules a small release board, prints the critical path and slack,
then forecasts the finish week from the team's recent throughput.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.scheduling import TaskNode, schedule_summary  # noqa: E402


def main() -> None:
    board = [
        TaskNode("design", "Design review", 0, status="done"),
        TaskNode("api", "Payments API", 8, status="doing", depends_on=("design",)),
        TaskNode("ui", "Checkout UI", 6, status="doing", depends_on=("design",)),
        TaskNode("qa", "Release QA", 4, depends_on=("api", "ui")),
        TaskNode("launch", "Launch", 2, depends_on=("qa",)),
    ]
    summary = schedule_summary(
        board,
        wip_limits={"doing": 2},
        weekly_throughput=[2, 3, 3, 4, 2, 5],
    )
    print("Critical path:", " -> ".join(summary["critical_path"]))
    print(f"Project length: {summary['project_hours']:.0f}h of chained work")
    print("Ready now:", ", ".join(summary["ready"]) or "nothing")
    print("Blocked:", json.dumps(summary["blocked_by"]))
    forecast = summary["forecast"]
    print(
        f"Forecast for {forecast['remaining_items']} remaining items: "
        f"50% within {forecast['p50_weeks']} week(s), "
        f"85% within {forecast['p85_weeks']} week(s) "
        f"({forecast['trials']} Monte Carlo trials)"
    )


if __name__ == "__main__":
    main()
