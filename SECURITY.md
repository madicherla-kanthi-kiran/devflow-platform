# Security Policy — DevFlow Platform

- **Token & Org Isolation**: HS256 JWT required for every `/api/orgs/{org_id}/*` REST route and `/ws/orgs/{org_id}?token=...` WebSocket handshake (`1008` policy closure on unauthorized tokens).
- **Strict RBAC Matrix**: `viewer < member < admin < owner`, enforcing read/write boundaries at dependency resolution.
- **Validation & Rate Limiting**: Pydantic v2 `StrictSchema` (`extra="forbid"`), sliding-window HTTP `429` limiter, explicit CORS origins, strict CSP (`connect-src 'self' ws: wss:`), and sanitized 500 JSON responses.
