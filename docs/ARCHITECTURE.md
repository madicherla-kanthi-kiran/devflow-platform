# Architecture — DevFlow Real-Time Collaboration Platform

```mermaid
sequenceDiagram
    participant C1 as Client A (React + WS)
    participant API as FastAPI + RBAC
    participant DB as SQLite WAL / PostgreSQL
    participant Hub as OrgConnectionManager
    participant C2 as Client B (React + WS)

    C2->>Hub: WS /ws/orgs/{org_id}?token=JWT
    Hub-->>C2: presence_update (online_users)
    C1->>API: PATCH /tasks/{id} (move status / toggle subtask)
    API->>DB: Commit Task + ActivityLog + Notification
    API->>Hub: broadcast(org_id, delta_event)
    Hub-->>C2: task_moved / task_updated
```

## Components
1. **`backend/app/ws_manager.py`**: Organization-room WebSocket registry tracking online user presence and broadcasting mutation events.
2. **`backend/app/routers/`**: Auth, Org RBAC, Tasks + Subtask Checklists, Comments, Notifications, Activity Logs, Calendar, and Velocity Analytics.
3. **`frontend/src/App.tsx`**: Live 5-column Kanban, `Ctrl+K` quick task switcher, interactive Subtask Checklist modal, Calendar deadlines, Activity feed, and SVG charts.
