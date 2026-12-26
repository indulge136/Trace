from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core import Base, Entity


class Topic(Entity, Base):
    __tablename__ = "topics"
    name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(default="active", index=True)
    rank: Mapped[int] = mapped_column(default=0)
    merged_into: Mapped[str | None] = mapped_column(ForeignKey("topics.id"))


class TopicName(Entity, Base):
    __tablename__ = "topic_names"
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    normalized_name: Mapped[str] = mapped_column(Text, unique=True)
    is_primary: Mapped[bool] = mapped_column(default=False)


class TopicAudit(Entity, Base):
    __tablename__ = "topic_audit"
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    topic_id: Mapped[str] = mapped_column(ForeignKey("topics.id"))
    details: Mapped[dict] = mapped_column(JSON)


class MateTemplate(Entity, Base):
    __tablename__ = "mate_templates"
    name: Mapped[str] = mapped_column(String(60), unique=True)
    body: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(default="either")
    topics: Mapped[list] = mapped_column(JSON, default=list)
    preferences: Mapped[list] = mapped_column(JSON, default=list)


class MatePost(Entity, Base):
    __tablename__ = "mate_posts"
    __table_args__ = (Index("ix_mates_active_by_place", "status", "state", "node_id", "created_at"),)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str | None] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(default="either")
    meal_type: Mapped[str | None] = mapped_column(String(16))
    node_id: Mapped[str | None] = mapped_column(ForeignKey("places.id"), index=True)
    source_record_id: Mapped[str | None] = mapped_column(ForeignKey("records.id", ondelete="SET NULL"))
    people_min: Mapped[int | None]
    people_max: Mapped[int | None]
    status: Mapped[str] = mapped_column(default="active")  # moderation and deletion
    state: Mapped[str] = mapped_column(default="open")  # author-controlled recruitment
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    topics: Mapped[list] = mapped_column(JSON, default=list)
    preferences: Mapped[list] = mapped_column(JSON, default=list)
    windows: Mapped[list] = mapped_column(JSON, default=list)


class MateReply(Entity, Base):
    __tablename__ = "mate_replies"
    __table_args__ = (
        Index(
            "uq_mate_active_response",
            "post_id",
            "author_id",
            unique=True,
            postgresql_where=text("root_id IS NULL AND status != 'deleted'"),
            sqlite_where=text("root_id IS NULL AND status != 'deleted'"),
        ),
        Index("ix_mate_discussion", "post_id", "root_id", "created_at"),
    )
    post_id: Mapped[str] = mapped_column(ForeignKey("mate_posts.id"))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    root_id: Mapped[str | None] = mapped_column(ForeignKey("mate_replies.id"))
    body: Mapped[str] = mapped_column(Text)
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id"))
    topic_label_snapshot: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(default="active")
