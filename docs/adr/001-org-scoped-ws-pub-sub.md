# ADR-001: Organization-Scoped Starlette WebSocket Pub/Sub Hub

- **Status**: Accepted
- **Context**: Team Kanban boards lose responsiveness under naive polling and leak cross-tenant updates if sockets are not strictly bound to verified organization memberships.
- **Decision**: Authenticate WebSocket handshakes with JWT + `OrgMember` verification before `.accept()`, group connections per `org_id` inside `OrgConnectionManager`, and push REST mutation deltas (`task_created`, `task_moved`, `task_updated`, `comment_added`) directly upon DB commit.
- **Consequences**: Sub-millisecond UI updates across connected clients without polling overhead or third-party broker setup.
