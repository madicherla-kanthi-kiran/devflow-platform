import json
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ActivityLog, Notification, OrgMember, Task, TaskComment, User
from app.schemas import CommentCreate, CommentOut, TaskCreate, TaskOut, TaskUpdate
from app.security import assert_org_role, get_current_user
from app.ws_manager import ws_manager

router = APIRouter(prefix="/api/orgs/{org_id}/tasks", tags=["tasks"])


def _serialize_task(t: Task) -> TaskOut:
    try:
        labels = json.loads(t.labels_json or "[]")
    except json.JSONDecodeError:
        labels = []
    try:
        subtasks = json.loads(t.subtasks_json or "[]")
    except json.JSONDecodeError:
        subtasks = []
    return TaskOut(
        id=t.id,
        org_id=t.org_id,
        creator_id=t.creator_id,
        assignee_id=t.assignee_id,
        title=t.title,
        description=t.description,
        status=t.status,
        priority=t.priority,
        position=t.position,
        due_date=t.due_date,
        labels=labels,
        subtasks=subtasks,
        comment_count=len(t.comments),
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
) -> list[TaskOut]:
    assert_org_role(db, org_id, current_user.id, "viewer")
    query = db.query(Task).filter(Task.org_id == org_id)
    if status_filter:
        query = query.filter(Task.status == status_filter)
    if priority:
        query = query.filter(Task.priority == priority)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(Task.title.ilike(like), Task.description.ilike(like)))
    tasks = query.order_by(Task.position.asc(), Task.id.desc()).all()
    return [_serialize_task(t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    org_id: int,
    payload: TaskCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TaskOut:
    assert_org_role(db, org_id, current_user.id, "member")
    if payload.assignee_id is not None:
        is_member = (
            db.query(OrgMember)
            .filter(OrgMember.org_id == org_id, OrgMember.user_id == payload.assignee_id)
            .first()
        )
        if not is_member:
            raise HTTPException(status_code=422, detail="Assignee is not an organization member")

    max_pos = db.query(Task).filter(Task.org_id == org_id, Task.status == payload.status).count()
    task = Task(
        org_id=org_id,
        creator_id=current_user.id,
        assignee_id=payload.assignee_id,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        position=max_pos,
        due_date=payload.due_date,
        labels_json=json.dumps(payload.labels),
        subtasks_json=json.dumps([s.model_dump() for s in payload.subtasks]),
    )
    db.add(task)
    db.flush()
    db.add(
        ActivityLog(
            org_id=org_id,
            actor_name=current_user.full_name,
            action="task_created",
            detail=f"Created task '{task.title}' in {task.status}",
        )
    )
    if task.assignee_id and task.assignee_id != current_user.id:
        db.add(
            Notification(
                org_id=org_id,
                user_id=task.assignee_id,
                message=f"{current_user.full_name} assigned you '{task.title}'",
            )
        )
    db.commit()
    db.refresh(task)
    out = _serialize_task(task)
    await ws_manager.broadcast(
        org_id,
        {
            "type": "task_created",
            "org_id": org_id,
            "actor": current_user.full_name,
            "task": out.model_dump(mode="json"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return out


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    org_id: int,
    task_id: int,
    payload: TaskUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TaskOut:
    assert_org_role(db, org_id, current_user.id, "member")
    task = db.query(Task).filter(Task.id == task_id, Task.org_id == org_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    prev_status = task.status
    updates = payload.model_dump(exclude_unset=True)
    for field in ("title", "description", "status", "priority", "position", "assignee_id", "due_date"):
        if field in updates:
            setattr(task, field, updates[field])
    if "labels" in updates and updates["labels"] is not None:
        task.labels_json = json.dumps(updates["labels"])
    if "subtasks" in updates and updates["subtasks"] is not None:
        task.subtasks_json = json.dumps(updates["subtasks"])

    action = "task_moved" if payload.status and payload.status != prev_status else "task_updated"
    detail = (
        f"Moved '{task.title}' from {prev_status} to {task.status}"
        if action == "task_moved"
        else f"Updated '{task.title}'"
    )
    db.add(ActivityLog(org_id=org_id, actor_name=current_user.full_name, action=action, detail=detail))
    db.commit()
    db.refresh(task)
    out = _serialize_task(task)
    await ws_manager.broadcast(
        org_id,
        {
            "type": action,
            "org_id": org_id,
            "actor": current_user.full_name,
            "task": out.model_dump(mode="json"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return out


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    org_id: int,
    task_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    assert_org_role(db, org_id, current_user.id, "member")
    task = db.query(Task).filter(Task.id == task_id, Task.org_id == org_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    title = task.title
    db.delete(task)
    db.add(
        ActivityLog(
            org_id=org_id,
            actor_name=current_user.full_name,
            action="task_deleted",
            detail=f"Deleted '{title}'",
        )
    )
    db.commit()
    await ws_manager.broadcast(
        org_id,
        {
            "type": "task_deleted",
            "org_id": org_id,
            "actor": current_user.full_name,
            "task_id": task_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@router.get("/{task_id}/comments", response_model=list[CommentOut])
def list_comments(
    org_id: int,
    task_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CommentOut]:
    assert_org_role(db, org_id, current_user.id, "viewer")
    task = db.query(Task).filter(Task.id == task_id, Task.org_id == org_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    rows = (
        db.query(TaskComment, User.full_name)
        .join(User, TaskComment.author_id == User.id)
        .filter(TaskComment.task_id == task_id)
        .order_by(TaskComment.created_at.asc())
        .all()
    )
    return [
        CommentOut(id=c.id, task_id=c.task_id, author_id=c.author_id, author_name=name, body=c.body, created_at=c.created_at)
        for c, name in rows
    ]


@router.post("/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def add_comment(
    org_id: int,
    task_id: int,
    payload: CommentCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CommentOut:
    assert_org_role(db, org_id, current_user.id, "member")
    task = db.query(Task).filter(Task.id == task_id, Task.org_id == org_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    comment = TaskComment(task_id=task_id, author_id=current_user.id, body=payload.body)
    db.add(comment)
    db.add(
        ActivityLog(
            org_id=org_id,
            actor_name=current_user.full_name,
            action="comment_added",
            detail=f"Commented on '{task.title}'",
        )
    )
    if task.assignee_id and task.assignee_id != current_user.id:
        db.add(
            Notification(
                org_id=org_id,
                user_id=task.assignee_id,
                message=f"{current_user.full_name} commented on '{task.title}'",
            )
        )
    db.commit()
    db.refresh(comment)
    out = CommentOut(
        id=comment.id,
        task_id=comment.task_id,
        author_id=comment.author_id,
        author_name=current_user.full_name,
        body=comment.body,
        created_at=comment.created_at,
    )
    await ws_manager.broadcast(
        org_id,
        {
            "type": "comment_added",
            "org_id": org_id,
            "task_id": task_id,
            "comment": out.model_dump(mode="json"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    return out
