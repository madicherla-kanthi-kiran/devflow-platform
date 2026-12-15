# DevFlow — Real-Time Engineering Collaboration Platform

Organization-scoped engineering delivery platform combining a **FastAPI REST & WebSocket backend**, **SQLAlchemy 2.x (SQLite WAL / PostgreSQL)**, **PBKDF2 + HS256 JWT RBAC**, and a **React 18 + TypeScript** Kanban & Sprint Analytics UI.

## Key Engineering Features
- **Real-Time WebSocket Broadcast Hub (`backend/app/ws_manager.py`, `routers/ws.py`)**: Organization-scoped `/ws/orgs/{org_id}?token=...` channel pushing `presence_update`, `task_created`, `task_moved`, `task_updated`, `task_deleted`, and `comment_added` events instantaneously across connected team members with auto-reconnect UI indicator.
- **Role-Based Kanban & Workflow**: 5-column drag-and-drop & accessible dropdown Kanban (`backlog`, `todo`, `in_progress`, `in_review`, `done`), task comments, assignee notifications, chronological activity logs, search/priority filtering, calendar deadlines view, and SVG analytics chart.
- **Security Controls**: `StrictSchema` (`extra="forbid"`), sliding-window HTTP `429` rate limiter, explicit CORS allowlist, security headers, and sanitized HTTP 500 error responses.

## Local Setup & Verification
```bash
cd backend && pip install -r requirements.txt && pytest -v
cd frontend && npm install && npm run build
```
