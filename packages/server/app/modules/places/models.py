from datetime import date, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core import Base, Entity


class Question(Entity, Base):
    __tablename__ = "questions"

    asker_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    node_id: Mapped[str] = mapped_column(ForeignKey("places.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="active", index=True)
    media_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    topics: Mapped[list[dict]] = mapped_column(JSON, default=list)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuestionNote(Entity, Base):
    __tablename__ = "question_notes"

    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), index=True)
    body: Mapped[str] = mapped_column(Text)


class Answer(Entity, Base):
    __tablename__ = "answers"

    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    question_id: Mapped[str] = mapped_column(ForeignKey("questions.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="active", index=True)
    source: Mapped[str | None]
    observed_date: Mapped[date | None]
    helpful_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    media_ids: Mapped[list[str]] = mapped_column(JSON, default=list)


class Correction(Entity, Base):
    __tablename__ = "place_corrections"

    node_id: Mapped[str] = mapped_column(ForeignKey("places.id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="pending")
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class DirectoryAction(Entity, Base):
    __tablename__ = "place_actions"

    node_id: Mapped[str] = mapped_column(ForeignKey("places.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)
