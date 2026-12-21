# Roadmap

Real-time collaboration board over WebSockets: presence, comments,
notifications and calendar. FastAPI, WebSockets, React/TypeScript, 5 tests.

## Now
- WebSocket reconnect and backpressure tests (slow client must not stall
  the room).
- Presence expiry so stale users disappear after disconnect.

## Next
- Notification delivery log with read state.
- Board activity history with undo for card moves.

## Later
- Horizontal scaling notes: what breaks with more than one instance and
  the pub/sub change it needs.

## Not planned
- Offline editing until conflict handling is designed properly.
