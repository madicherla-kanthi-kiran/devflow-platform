from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


TaskStatus = Literal["backlog", "todo", "in_progress", "in_review", "done"]
TaskPriority = Literal["low", "medium", "high", "critical"]
OrgRole = Literal["owner", "admin", "member", "viewer"]


class RegisterRequest(StrictSchema):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(StrictSchema):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class OrgCreate(StrictSchema):
    name: str = Field(min_length=2, max_length=120)


class OrgOut(BaseModel):
    id: int
    name: str
    slug: str
    role: str
    owner_id: int
    created_at: datetime


class MemberInvite(StrictSchema):
    email: str = Field(min_length=5, max_length=255)
    role: Literal["admin", "member", "viewer"] = "member"


class MemberOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: str
    created_at: datetime


class SubtaskItem(StrictSchema):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=160)
    done: bool = False


class TaskCreate(StrictSchema):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    assignee_id: int | None = None
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    labels: list[str] = Field(default_factory=list, max_length=8)
    subtasks: list[SubtaskItem] = Field(default_factory=list, max_length=20)


class TaskUpdate(StrictSchema):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    position: int | None = Field(default=None, ge=0, le=10_000)
    assignee_id: int | None = None
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    labels: list[str] | None = Field(default=None, max_length=8)
    subtasks: list[SubtaskItem] | None = Field(default=None, max_length=20)


class TaskOut(BaseModel):
    id: int
    org_id: int
    creator_id: int | None
    assignee_id: int | None
    title: str
    description: str
    status: str
    priority: str
    position: int
    due_date: str | None
    labels: list[str]
    subtasks: list[dict]
    comment_count: int
    created_at: datetime
    updated_at: datetime


class CommentCreate(StrictSchema):
    body: str = Field(min_length=1, max_length=2000)


class CommentOut(BaseModel):
    id: int
    task_id: int
    author_id: int
    author_name: str
    body: str
    created_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int
    user_id: int
    message: str
    is_read: bool
    created_at: datetime


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int
    actor_name: str
    action: str
    detail: str
    created_at: datetime
