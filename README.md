# DevFlow — Real-Time Engineering Collaboration Platform

<p>
  <a href="https://github.com/madicherla-kanthi-kiran/devflow-platform/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/madicherla-kanthi-kiran/devflow-platform/ci.yml?branch=main&style=flat-square&logo=github" alt="CI Status"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-WebSockets-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI WS">
  <img src="https://img.shields.io/badge/React-18%20TypeScript-3178C6?style=flat-square&logo=react&logoColor=white" alt="React TS">
  <img src="https://img.shields.io/badge/License-MIT-yellow?style=flat-square" alt="License MIT">
</p>

Organization-scoped engineering delivery platform combining a **FastAPI REST + Starlette WebSocket Hub**, **SQLAlchemy 2.x (SQLite WAL / PostgreSQL)**, **PBKDF2 + PyJWT RBAC**, and a **React 18 + TypeScript** Kanban, Subtask Checklist & Velocity Analytics UI.

## Key Engineering Features
- **Real-Time WebSocket Room Pub/Sub (`backend/app/ws_manager.py`, `routers/ws.py`)**: JWT-authenticated `/ws/orgs/{org_id}` channels pushing live online presence plus `task_created`, `task_moved`, `task_updated`, `task_deleted`, and `comment_added` delta events.
- **Kanban, Subtasks, Comments & Sprint Velocity**: 5-column drag-and-drop & accessible Kanban, nested engineering subtask checklists, assignee notifications, immutable audit logs, calendar view, `GET /api/orgs/{org_id}/velocity`, and `Ctrl+K` quick task switcher.
- **Dependency Scheduling & Flow Forecast (`backend/app/scheduling.py`, `backend/app/flow_router.py`)**: authenticated, stateless `POST /api/flow/schedule` and `POST /api/flow/cycle-time` endpoints returning topological order, critical path, per-task slack windows, ready/blocked sets, WIP-limit violations, cycle-time percentiles, and a seeded Monte Carlo finish forecast from historical weekly throughput. Invalid graphs (cycles, unknown blockers, duplicate ids) return `422`, not `500`. See [docs/SCHEDULING.md](docs/SCHEDULING.md).
- **Security Controls**: `StrictSchema` (`extra="forbid"`), sliding-window HTTP `429` rate limiter, explicit CORS allowlist, strict CSP (`connect-src 'self' ws: wss:`), and sanitized 500 JSON errors.

## Architecture & Docs
- [Architecture Overview & Sequence Diagram](docs/ARCHITECTURE.md)
- [ADR-001: Organization-Scoped Starlette WebSocket Pub/Sub Hub](docs/adr/001-org-scoped-ws-pub-sub.md)
- [Scheduling & Flow Forecast](docs/SCHEDULING.md)
- [Security Policy](SECURITY.md)

## Architecture

```mermaid
flowchart LR
    UI[React Kanban UI] -->|REST| API[FastAPI]
    UI <-->|WebSocket rooms| WS[Org-scoped WS hub]
    API --> Auth[PBKDF2 + JWT RBAC]
    API --> DB[(SQLAlchemy: SQLite WAL / PostgreSQL)]
    API --> Flow[Flow scheduling + forecast]
    API -->|task / comment events| WS
    WS -->|presence + deltas| UI
```

## Quick Start & Verification
```bash
cd backend && pip install -r requirements.txt && pytest -v   # 32 tests
python scripts/benchmark_ws.py
python scripts/benchmark_scheduling.py
python examples/scheduling_demo.py
cd frontend && npm install && npm run build
```

## Repository layout

```
backend/    FastAPI REST + WebSocket hub, auth/RBAC, flow scheduling + pytest suite (32 tests)
frontend/   React 18 + TypeScript Kanban UI (Vite)
scripts/    WebSocket and scheduling benchmarks
examples/   Scheduling engine demo
deploy/     nginx configuration
docs/       architecture overview, ADRs and scheduling guide
```
