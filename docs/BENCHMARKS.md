# Benchmarks

Measured locally on 2026-12-21 (Python 3.12, single machine, synthetic/local workloads). These are reproducibility checks, not production capacity claims; rerun the command on your hardware before quoting a number.

`python scripts/benchmark_ws.py`

```json
{"broadcast_iterations": 10, "avg_rest_plus_ws_ms": 9.59, "p95_ms": 11.0}
```

In-process REST mutation plus WebSocket broadcast round trip; no network hop is included. Backend test suite: `5 passed in 1.86s` (`python -m pytest backend/tests -q`).
