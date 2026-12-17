from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ActivityLog, Notification, OrgMember, Task, User
from app.schemas import ActivityOut, NotificationOut
from app.security import assert_org_role, get_current_user

router = APIRouter(prefix="/api/orgs/{org_id}", tags=["org-meta"])


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[NotificationOut]:
    assert_org_role(db, org_id, current_user.id, "viewer")
    rows = (
        db.query(Notification)
        .filter(Notification.org_id == org_id, Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [NotificationOut.model_validate(r) for r in rows]


@router.post("/notifications/{notif_id}/read", response_model=NotificationOut)
def mark_notification_read(
    org_id: int,
    notif_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> NotificationOut:
    assert_org_role(db, org_id, current_user.id, "viewer")
    notif = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.org_id == org_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.get("/activity", response_model=list[ActivityOut])
def list_activity(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ActivityOut]:
    assert_org_role(db, org_id, current_user.id, "viewer")
    rows = (
        db.query(ActivityLog)
        .filter(ActivityLog.org_id == org_id)
        .order_by(ActivityLog.created_at.desc())
        .limit(60)
        .all()
    )
    return [ActivityOut.model_validate(r) for r in rows]


@router.get("/analytics")
def org_analytics(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    assert_org_role(db, org_id, current_user.id, "viewer")
    tasks = db.query(Task).filter(Task.org_id == org_id).all()
    members_count = db.query(OrgMember).filter(OrgMember.org_id == org_id).count()
    by_status = {s: 0 for s in ("backlog", "todo", "in_progress", "in_review", "done")}
    by_priority = {p: 0 for p in ("low", "medium", "high", "critical")}
    for t in tasks:
        by_status[t.status] = by_status.get(t.status, 0) + 1
        by_priority[t.priority] = by_priority.get(t.priority, 0) + 1

    total = len(tasks)
    done = by_status["done"]
    completion_pct = round((done / total) * 100.0, 1) if total else 0.0
    return {
        "total_tasks": total,
        "done_tasks": done,
        "completion_rate_pct": completion_pct,
        "members": members_count,
        "by_status": by_status,
        "by_priority": by_priority,
    }


@router.get("/calendar")
def org_calendar(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    assert_org_role(db, org_id, current_user.id, "viewer")
    tasks = db.query(Task).filter(Task.org_id == org_id, Task.due_date.is_not(None)).order_by(Task.due_date.asc()).all()
    grouped: dict[str, list[dict]] = defaultdict(list)
    for t in tasks:
        if t.due_date:
            grouped[t.due_date].append({"id": t.id, "title": t.title, "status": t.status, "priority": t.priority})
    return {"days": [{"date": d, "tasks": items} for d, items in sorted(grouped.items())]}


@router.get("/velocity")
def org_velocity(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    import json

    assert_org_role(db, org_id, current_user.id, "viewer")
    tasks = db.query(Task).filter(Task.org_id == org_id).all()
    total_sub = 0
    done_sub = 0
    open_critical = 0
    open_high = 0
    for t in tasks:
        try:
            subs = json.loads(t.subtasks_json or "[]")
        except json.JSONDecodeError:
            subs = []
        total_sub += len(subs)
        done_sub += sum(1 for s in subs if isinstance(s, dict) and s.get("done"))
        if t.status != "done":
            if t.priority == "critical":
                open_critical += 1
            elif t.priority == "high":
                open_high += 1

    total = len(tasks)
    done = sum(1 for t in tasks if t.status == "done")
    return {
        "total_tasks": total,
        "done_tasks": done,
        "task_completion_pct": round((done / total) * 100.0, 1) if total else 0.0,
        "total_subtasks": total_sub,
        "completed_subtasks": done_sub,
        "subtask_completion_pct": round((done_sub / total_sub) * 100.0, 1) if total_sub else 0.0,
        "open_critical": open_critical,
        "open_high": open_high,
    }
