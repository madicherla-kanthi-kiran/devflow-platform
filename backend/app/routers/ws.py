from typing import Annotated

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import OrgMember, User
from app.security import decode_access_token
from app.ws_manager import ws_manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/orgs/{org_id}")
async def org_websocket(
    websocket: WebSocket,
    org_id: int,
    db: Annotated[Session, Depends(get_db)],
    token: str = Query(default=""),
) -> None:
    if not token:
        await websocket.close(code=1008)
        return

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
        user = db.get(User, user_id)
        member = (
            db.query(OrgMember)
            .filter(OrgMember.org_id == org_id, OrgMember.user_id == user_id)
            .first()
        )
        if not user or not member:
            await websocket.close(code=1008)
            return
        user_name = user.full_name
    except Exception:
        await websocket.close(code=1008)
        return
    finally:
        db.close()

    await ws_manager.connect(org_id, websocket, user_id, user_name)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong", "org_id": org_id})
    except WebSocketDisconnect:
        await ws_manager.disconnect(org_id, websocket)
    except Exception:
        await ws_manager.disconnect(org_id, websocket)
