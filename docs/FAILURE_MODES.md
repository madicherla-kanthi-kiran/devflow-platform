# Failure Modes

Known limits, stated plainly. Each entry says what breaks, why, and what to do instead.

## Real-time sync

- **WebSocket hub is in-process.** Org rooms and presence live in one backend instance; a second replica will not see the first replica's broadcasts. Add a shared pub/sub (e.g. Redis) before scaling out.
- **Missed events are not replayed.** A client disconnected during a task move must refetch board state on reconnect; deltas alone will leave it stale.
- **Presence is connection-based.** A crashed tab can look online until its socket times out.

## Data

- **SQLite WAL is single-writer.** Fine for one instance; move to PostgreSQL for concurrent writers.
- **Velocity analytics reflect recorded activity only.** Bulk imports or direct DB edits bypass the activity log and skew the numbers.
