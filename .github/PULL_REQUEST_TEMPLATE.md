## Summary
Describe the REST/WebSocket contract, Kanban workflow, or UI improvement.

## Verification Checklist
- [ ] `cd backend && pytest -v` passes (including WebSocket broadcast tests)
- [ ] `python scripts/benchmark_ws.py` completes cleanly
- [ ] `cd frontend && npm run build` succeeds
