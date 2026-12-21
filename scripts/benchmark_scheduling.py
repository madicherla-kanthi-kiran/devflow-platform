"""Benchmark the scheduling engine on synthetic boards.

Usage (from the repository root):

    python scripts/benchmark_scheduling.py

Builds layered DAGs (each task blocked by two tasks in the previous
layer), times a full CPM schedule, and times a 10k-trial forecast.
Numbers are wall-clock on the machine running the script; they are a
regression check, not a marketing claim.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.scheduling import TaskNode, schedule, throughput_forecast  # noqa: E402


def layered_board(layers: int, width: int) -> list[TaskNode]:
    tasks: list[TaskNode] = []
    for layer in range(layers):
        for slot in range(width):
            deps: tuple[str, ...] = ()
            if layer:
                deps = (
                    f"L{layer - 1}-{slot}",
                    f"L{layer - 1}-{(slot + 1) % width}",
                )
            tasks.append(
                TaskNode(
                    f"L{layer}-{slot}",
                    estimate_hours=1.0 + (slot % 5),
                    depends_on=deps,
                )
            )
    return tasks


def main() -> None:
    for layers, width in [(20, 10), (100, 20), (250, 40)]:
        board = layered_board(layers, width)
        start = time.perf_counter()
        result = schedule(board)
        elapsed_ms = (time.perf_counter() - start) * 1000
        print(
            f"schedule: {len(board):>6} tasks, "
            f"critical path {len(result.critical_path):>4} tasks / "
            f"{result.project_hours:>7.0f}h, {elapsed_ms:8.2f} ms"
        )

    start = time.perf_counter()
    forecast = throughput_forecast(120, [8, 11, 9, 14, 10, 12], trials=10_000)
    elapsed_ms = (time.perf_counter() - start) * 1000
    print(
        f"forecast: 120 items, p50 {forecast.p50_weeks}w / "
        f"p85 {forecast.p85_weeks}w / p95 {forecast.p95_weeks}w, "
        f"{elapsed_ms:.2f} ms for 10,000 trials"
    )


if __name__ == "__main__":
    main()
