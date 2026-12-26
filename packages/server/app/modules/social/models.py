"""Relationships and inbox data. Only a pending request owns its pair_key."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core import Base, Entity


class RequestData(Entity):
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(default="pending")
    pair_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    note: Mapped[str] = mapped_column(default="")


class FriendRequest(RequestData, Base):
    __tablename__ = "friend_requests"


class ContactRequest(RequestData, Base):
    __tablename__ = "contact_requests"
    post_id: Mapped[str | None]
    conversation_id: Mapped[str | None]


class Invite(Entity, Base):
    __tablename__ = "invites"
    inviter_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Group(Entity, Base):
    __tablename__ = "groups"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str]


class GroupMember(Entity, Base):
    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "user_id"),)
    group_id: Mapped[str] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class Conversation(Entity, Base):
    __tablename__ = "conversations"
    user_low: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    user_high: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    pair_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Entity, Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "sender_id", "request_key"),)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str]
    request_key: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="active")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MealPlan(Entity, Base):
    """The invitation is also a message, with the same visibility and report target."""

    __tablename__ = "meal_plans"
    id: Mapped[str] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    meal_type: Mapped[str]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    venue: Mapped[str]
    place_id: Mapped[str | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="pending")


class Report(Entity, Base):
    __tablename__ = "reports"
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str]
    target_id: Mapped[str]
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending", index=True)


class ModerationAction(Entity, Base):
    __tablename__ = "moderation_actions"
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    reason: Mapped[str]


class ExportJob(Entity, Base):
    __tablename__ = "exports"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
