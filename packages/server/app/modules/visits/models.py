from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core import Base, Entity


class Task(Entity, Base):
    __tablename__ = "visit_tasks"
    __table_args__ = (
        Index("ix_visit_due", "status", "next_action_at"),
        CheckConstraint("amount BETWEEN 0 AND 20", name="ck_visit_amount"),
    )
    requester_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    helper_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    place_id: Mapped[str] = mapped_column(ForeignKey("places.id"), index=True)
    place_name: Mapped[str]
    title: Mapped[str]
    questions: Mapped[list] = mapped_column(JSON)
    timezone: Mapped[str]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    planned_visit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    private_rule: Mapped[str] = mapped_column(default="")
    decision: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="open")
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    amount: Mapped[int]
    reward_state: Mapped[str] = mapped_column(default="reserved")
    revision: Mapped[dict] = mapped_column(JSON, default=dict)
    rules_version: Mapped[int] = mapped_column(default=1)
    thanks_body: Mapped[str | None]
    thanked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Claim(Entity, Base):
    __tablename__ = "visit_claims"
    __table_args__ = (UniqueConstraint("task_id", "helper_id"),)
    task_id: Mapped[str] = mapped_column(ForeignKey("visit_tasks.id"), index=True)
    helper_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    # NULL releases the slot without losing historical attempts.
    active_helper: Mapped[str | None] = mapped_column(unique=True)
    active_task: Mapped[str | None] = mapped_column(unique=True)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proximity: Mapped[str | None]
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Report(Entity, Base):
    __tablename__ = "visit_reports"
    __table_args__ = (UniqueConstraint("claim_id", "edition"),)
    claim_id: Mapped[str] = mapped_column(ForeignKey("visit_claims.id"))
    task_id: Mapped[str] = mapped_column(ForeignKey("visit_tasks.id"), index=True)
    edition: Mapped[int]
    answers: Mapped[list] = mapped_column(JSON)
    media_ids: Mapped[list] = mapped_column(JSON)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Entity, Base):
    __tablename__ = "visit_disputes"
    task_id: Mapped[str] = mapped_column(ForeignKey("visit_tasks.id"), unique=True)
    reason: Mapped[str]
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    verdict: Mapped[str | None]
    explanation: Mapped[str | None]


class Event(Entity, Base):
    __tablename__ = "visit_events"
    task_id: Mapped[str] = mapped_column(ForeignKey("visit_tasks.id"), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    status: Mapped[str]


class Account(Entity, Base):
    __tablename__ = "visit_demo_accounts"
    __table_args__ = (CheckConstraint("available>=0 AND reserved>=0"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True)
    available: Mapped[int] = mapped_column(default=100)
    reserved: Mapped[int] = mapped_column(default=0)


class Entry(Entity, Base):
    __tablename__ = "visit_ledger"
    business_key: Mapped[str] = mapped_column(unique=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("visit_tasks.id"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str]
    amount: Mapped[int]
