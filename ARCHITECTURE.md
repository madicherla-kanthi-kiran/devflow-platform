# Architecture — DevFlow Real-Time Collaboration Platform

1. **Identity & Org Isolation (`backend/app/security.py`)**: PBKDF2-HMAC-SHA256 (`120k` rounds), HS256 JWT tokens, and 4-tier RBAC (`owner > admin > member > viewer`) enforced on every `/api/orgs/{org_id}/*` endpoint and WebSocket handshake.
2. **Real-Time Pub/Sub (`backend/app/ws_manager.py`)**: `OrgConnectionManager` tracks active WebSocket sockets per `org_id`, maintains live online user presence, and broadcasts JSON event deltas whenever tasks or comments mutate.
3. **Persistence (`backend/app/models.py`)**: Relational schema (`User`, `Organization`, `OrgMember`, `Task`, `TaskComment`, `Notification`, `ActivityLog`) with cascade foreign keys enabled on SQLite WAL (`PRAGMA foreign_keys=ON`) and PostgreSQL readiness.
