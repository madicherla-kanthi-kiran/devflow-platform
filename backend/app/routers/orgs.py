import json
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ActivityLog, Organization, OrgMember, Task, User
from app.schemas import MemberInvite, MemberOut, OrgCreate, OrgOut
from app.security import assert_org_role, get_current_user

router = APIRouter(prefix="/api/orgs", tags=["organizations"])


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"


SEED_TASKS = [
    ("Implement WebSocket org room fanout", "in_progress", "high", "2026-12-20", ["backend", "realtime"]),
    ("Harden JWT & sliding-window rate limiter", "done", "critical", "2026-12-16", ["security"]),
    ("Build 5-column Kanban keyboard reorder", "in_review", "medium", "2026-12-22", ["frontend", "ux"]),
    ("Add PostgreSQL migration index on tasks(org_id)", "todo", "high", "2026-12-24", ["database"]),
    ("Document API contracts in OpenAPI schema", "backlog", "low", "2026-12-28", ["docs"]),
]


@router.get("", response_model=list[OrgOut])
def list_orgs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[OrgOut]:
    rows = (
        db.query(Organization, OrgMember.role)
        .join(OrgMember, Organization.id == OrgMember.org_id)
        .filter(OrgMember.user_id == current_user.id)
        .order_by(Organization.created_at.asc())
        .all()
    )
    return [
        OrgOut(id=o.id, name=o.name, slug=o.slug, role=role, owner_id=o.owner_id, created_at=o.created_at)
        for o, role in rows
    ]


@router.post("", response_model=OrgOut, status_code=status.HTTP_201_CREATED)
def create_org(
    payload: OrgCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrgOut:
    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 1
    while db.query(Organization).filter(Organization.slug == slug).first():
        idx += 1
        slug = f"{base_slug}-{idx}"

    org = Organization(name=payload.name, slug=slug, owner_id=current_user.id)
    db.add(org)
    db.flush()
    db.add(OrgMember(org_id=org.id, user_id=current_user.id, role="owner"))
    db.commit()
    db.refresh(org)
    return OrgOut(id=org.id, name=org.name, slug=org.slug, role="owner", owner_id=org.owner_id, created_at=org.created_at)


@router.get("/{org_id}/members", response_model=list[MemberOut])
def list_members(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[MemberOut]:
    assert_org_role(db, org_id, current_user.id, "viewer")
    rows = (
        db.query(OrgMember, User)
        .join(User, OrgMember.user_id == User.id)
        .filter(OrgMember.org_id == org_id)
        .order_by(OrgMember.created_at.asc())
        .all()
    )
    return [
        MemberOut(
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/{org_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(
    org_id: int,
    payload: MemberInvite,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MemberOut:
    assert_org_role(db, org_id, current_user.id, "admin")
    target = db.query(User).filter(User.email == payload.email.lower()).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found")
    existing = (
        db.query(OrgMember)
        .filter(OrgMember.org_id == org_id, OrgMember.user_id == target.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="User is already a member")

    member = OrgMember(org_id=org_id, user_id=target.id, role=payload.role)
    db.add(member)
    db.add(
        ActivityLog(
            org_id=org_id,
            actor_name=current_user.full_name,
            action="member_added",
            detail=f"Added {target.email} as {payload.role}",
        )
    )
    db.commit()
    db.refresh(member)
    return MemberOut(
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=member.role,
        created_at=member.created_at,
    )


@router.post("/{org_id}/seed")
def seed_sprint_tasks(
    org_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    assert_org_role(db, org_id, current_user.id, "member")
    existing = {row[0] for row in db.query(Task.title).filter(Task.org_id == org_id).all()}
    created = 0
    for idx, (title, st, prio, due, labels) in enumerate(SEED_TASKS):
        if title in existing:
            continue
        db.add(
            Task(
                org_id=org_id,
                creator_id=current_user.id,
                assignee_id=current_user.id,
                title=title,
                description=f"Sprint task: {title}",
                status=st,
                priority=prio,
                position=idx,
                due_date=due,
                labels_json=json.dumps(labels),
            )
        )
        created += 1
    if created:
        db.add(
            ActivityLog(
                org_id=org_id,
                actor_name=current_user.full_name,
                action="sprint_seeded",
                detail=f"Seeded {created} engineering sprint tasks",
            )
        )
    db.commit()
    return {"created": created}
