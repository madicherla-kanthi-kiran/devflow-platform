# Contributing — DevFlow Platform

1. Run WebSocket and RBAC integration tests (`cd backend && pytest -v`) and fan-out benchmark (`python scripts/benchmark_ws.py`).
2. Verify frontend TypeScript + Vite build (`cd frontend && npm run build`).
3. Update `docs/adr/` when changing WebSocket event envelopes or RBAC permissions.
