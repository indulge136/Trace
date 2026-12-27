from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core import Base, Entity


class Atlas(Entity, Base):
    __tablename__ = "atlases"
    __table_args__ = (CheckConstraint("sender_id <> recipient_id"),)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    pair_key: Mapped[str | None] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(default="pending")
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Duet(Entity, Base):
    __tablename__ = "atlas_duets"
    atlas_id: Mapped[str] = mapped_column(ForeignKey("atlases.id"), index=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    prompt: Mapped[str]
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DuetFrame(Entity, Base):
    __tablename__ = "atlas_duet_frames"
    __table_args__ = (UniqueConstraint("duet_id", "author_id"),)
    duet_id: Mapped[str] = mapped_column(ForeignKey("atlas_duets.id"))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    photo: Mapped[str] = mapped_column(ForeignKey("media_assets.id"), unique=True)
    caption: Mapped[str] = mapped_column(default="")


class Moment(Base):
    """Reference a specific share grant, never duplicate a record or its media."""

    __tablename__ = "atlas_moments"
    atlas_id: Mapped[str] = mapped_column(ForeignKey("atlases.id"), primary_key=True)
    recipient_id: Mapped[str] = mapped_column(
        ForeignKey("record_recipients.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Spot(Entity, Base):
    __tablename__ = "atlas_places"
    __table_args__ = (UniqueConstraint("atlas_id", "public_id"),)
    atlas_id: Mapped[str] = mapped_column(ForeignKey("atlases.id"), index=True)
    public_id: Mapped[str | None] = mapped_column(ForeignKey("places.id"))
    name: Mapped[str]
    city: Mapped[str] = mapped_column(default="")
    lat: Mapped[float | None]
    lon: Mapped[float | None]


class Interest(Entity, Base):
    __tablename__ = "atlas_interests"
    __table_args__ = (UniqueConstraint("place_id", "user_id"),)
    place_id: Mapped[str] = mapped_column(ForeignKey("atlas_places.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class Trip(Entity, Base):
    __tablename__ = "atlas_trips"
    atlas_id: Mapped[str] = mapped_column(ForeignKey("atlases.id"), index=True)
    title: Mapped[str]
    start: Mapped[date]
    end: Mapped[date]
    finished: Mapped[bool] = mapped_column(default=False)
    cover: Mapped[str | None]


class Plan(Entity, Base):
    __tablename__ = "atlas_plans"
    trip_id: Mapped[str] = mapped_column(ForeignKey("atlas_trips.id"), index=True)
    place_id: Mapped[str] = mapped_column(ForeignKey("atlas_places.id"))
    day: Mapped[date]
    position: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="pending")
    decision: Mapped[str] = mapped_column(default="later")
    reason: Mapped[str] = mapped_column(default="")
    alternative_id: Mapped[str | None]
    source_id: Mapped[str | None] = mapped_column(
        ForeignKey("atlas_plans.id"), unique=True
    )


class Stop(Entity, Base):
    __tablename__ = "atlas_stops"
    trip_id: Mapped[str] = mapped_column(ForeignKey("atlas_trips.id"), index=True)
    place_id: Mapped[str] = mapped_column(ForeignKey("atlas_places.id"))
    plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("atlas_plans.id"), unique=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str]
    day: Mapped[date]


class Entry(Entity, Base):
    __tablename__ = "atlas_contributions"
    __table_args__ = (UniqueConstraint("stop_id", "author_id"),)
    stop_id: Mapped[str] = mapped_column(ForeignKey("atlas_stops.id"))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    photos: Mapped[list[str]] = mapped_column(JSON, default=list)
    pick: Mapped[str | None]
    caption: Mapped[str] = mapped_column(default="")


class OverlapGrant(Entity, Base):
    __tablename__ = "atlas_overlap_grants"
    __table_args__ = (UniqueConstraint("atlas_id", "user_id"),)
    atlas_id: Mapped[str] = mapped_column(ForeignKey("atlases.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    choices: Mapped[dict[str, int]] = mapped_column(JSON)
