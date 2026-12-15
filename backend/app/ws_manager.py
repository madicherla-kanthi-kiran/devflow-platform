from collections import defaultdict
from datetime import datetime, timezone
from fastapi import WebSocket


class OrgConnectionManager:
    def __init__(self) -> None:
        self._rooms: dict[int, dict[WebSocket, dict]] = defaultdict(dict)

    async def connect(self, org_id: int, websocket: WebSocket, user_id: int, user_name: str) -> None:
        await websocket.accept()
        self._rooms[org_id][websocket] = {"user_id": user_id, "user_name": user_name}
        await self.broadcast(
            org_id,
            {
                "type": "presence_update",
                "org_id": org_id,
                "online_users": self.online_users(org_id),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def disconnect(self, org_id: int, websocket: WebSocket) -> None:
        room = self._rooms.get(org_id)
        if room and websocket in room:
            del room[websocket]
        if room:
            await self.broadcast(
                org_id,
                {
                    "type": "presence_update",
                    "org_id": org_id,
                    "online_users": self.online_users(org_id),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        elif org_id in self._rooms:
            del self._rooms[org_id]

    def online_users(self, org_id: int) -> list[dict]:
        seen: dict[int, str] = {}
        for meta in self._rooms.get(org_id, {}).values():
            seen[meta["user_id"]] = meta["user_name"]
        return [{"user_id": uid, "user_name": name} for uid, name in seen.items()]

    async def broadcast(self, org_id: int, message: dict) -> None:
        room = self._rooms.get(org_id, {})
        dead: list[WebSocket] = []
        for ws in list(room.keys()):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            room.pop(ws, None)


ws_manager = OrgConnectionManager()
