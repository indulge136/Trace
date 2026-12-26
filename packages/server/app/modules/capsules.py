"""Letters are returned only by an authenticated, eligible open request."""
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, Index, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.core import DB, Actor, Base, Entity, Place, fail, get_place, now, receipt, utc

router = APIRouter(prefix="/me/capsules", tags=["地点时光胶囊"])


class Capsule(Entity, Base):
    __tablename__ = "place_capsules"
    __table_args__ = (Index("ix_capsule_owner_place", "owner_id", "place_id"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    place_id: Mapped[str] = mapped_column(ForeignKey("places.id"))
    letter: Mapped[str] = mapped_column(deferred=True)
    unlock_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Seal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    place_id: str
    letter: str = Field(min_length=1, max_length=2000)
    unlock_at: AwareDatetime | None = None


class Envelope(BaseModel):
    id: str
    place_id: str
    place_name: str
    created_at: datetime
    unlock_at: datetime | None
    opened_at: datetime | None
    ready: bool


class Letter(BaseModel):
    letter: str


def ready(c):
    return utc(c.unlock_at) <= now() if c.unlock_at else c.returned_at is not None


def envelope(c, name):
    return Envelope(
        id=c.id, place_id=c.place_id, place_name=name, created_at=utc(c.created_at),
        unlock_at=utc(c.unlock_at) if c.unlock_at else None,
        opened_at=utc(c.opened_at) if c.opened_at else None, ready=ready(c),
    )


def owned(db, actor, key):
    c = db.scalar(select(Capsule).filter_by(id=key, owner_id=actor.id).with_for_update())
    if not c:
        fail(404, "找不到这封信")
    return c


def record_return(db, record):
    # Editor times have minute precision. Only new records enter this hook.
    minute = utc(record.occurred_at).replace(second=59, microsecond=999999)
    db.execute(update(Capsule).where(
        Capsule.owner_id == record.author_id, Capsule.place_id == record.location_id,
        Capsule.unlock_at.is_(None), Capsule.returned_at.is_(None),
        Capsule.created_at < record.created_at, Capsule.created_at <= minute,
    ).values(returned_at=record.created_at))


@router.get("")
def envelopes(db: DB, actor: Actor, place_id: str | None = None) -> list[Envelope]:
    stmt = select(Capsule, Place.name).join(Place).where(Capsule.owner_id == actor.id)
    if place_id:
        stmt = stmt.where(Capsule.place_id == place_id)
    return [envelope(c, name) for c, name in db.execute(stmt.order_by(Capsule.created_at.desc()))]


@router.post("", status_code=201)
def seal(data: Seal, request: Request, db: DB, actor: Actor) -> Envelope:
    ticket = receipt(db, actor, request, data.model_dump())
    if ticket and ticket.resource_id:
        c = owned(db, actor, ticket.resource_id)
        return envelope(c, db.get(Place, c.place_id).name)
    place = get_place(db, data.place_id, actor)
    if place.kind != "place":
        fail(422, "请选一个具体地点")
    if data.unlock_at and data.unlock_at <= now():
        fail(422, "请选择未来的时间")
    c = Capsule(owner_id=actor.id, place_id=place.id, letter=data.letter, unlock_at=data.unlock_at)
    db.add(c)
    db.flush()
    if ticket:
        ticket.resource_id = c.id
    return envelope(c, place.name)


@router.post("/{key}/open")
def open_letter(key: str, db: DB, actor: Actor) -> Letter:
    c = owned(db, actor, key)
    if not ready(c):
        fail(409, "这封信还没到开启的时候")
    if not c.opened_at:
        c.opened_at = now()
    return Letter(letter=c.letter)


@router.delete("/{key}", status_code=204)
def discard(key: str, db: DB, actor: Actor):
    db.delete(owned(db, actor, key))
