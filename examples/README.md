# Examples

- `python scripts/benchmark_ws.py` — REST mutation + WebSocket broadcast round-trip timing; results in docs/BENCHMARKS.md.
- Backend: `python -m pytest backend/tests -q` — auth/orgs, Kanban tasks, subtasks/velocity, analytics/calendar and WebSocket realtime.
- Full stack: see docker-compose.yml and the README quickstart.
