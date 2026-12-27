"""Only an eligible recipient can open a letter. Outgoing mail carries no read or visit receipts."""

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, Index, and_, delete, or_, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.core import (
    DB, Actor, Base, Block, Entity, Friendship, Notification, Place, User,
    fail, get_place, is_friend, notify, now, receipt, utc,
)
from app.modules.atlas.schemas import Person
from app.modules.social.relationships import lock_pair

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
    # Existing personal capsules have no sender or expiry. Only the owner can read either kind.
    sender_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", name="fk_capsule_sender"), index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class LetterInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    place_id: str
    letter: str = Field(min_length=1, max_length=2000)


class Seal(LetterInput):
    unlock_at: AwareDatetime | None = None


class CapsuleDelivery(LetterInput):
    recipient_id: str
    days: Literal[7, 30, 90, 365] = 90


class Envelope(BaseModel):
    id: str
    place_id: str
    place_name: str
    created_at: datetime
    unlock_at: datetime | None
    opened_at: datetime | None
    ready: bool
    sender: Person | None
    accepted_at: datetime | None
    expires_at: datetime | None


class SentEnvelope(BaseModel):
    id: str
    place_id: str
    place_name: str
    created_at: datetime
    recipient: Person
    expires_at: datetime


class Letter(BaseModel):
    letter: str


def ready(c):
    if c.sender_id and not c.accepted_at:
        return False
    return utc(c.unlock_at) <= now() if c.unlock_at else c.returned_at is not None


def envelope(c, name, sender=None):
    return Envelope(
        id=c.id, place_id=c.place_id, place_name=name, created_at=utc(c.created_at),
        unlock_at=utc(c.unlock_at) if c.unlock_at else None,
        opened_at=utc(c.opened_at) if c.opened_at else None, ready=ready(c), sender=sender,
        accepted_at=utc(c.accepted_at) if c.accepted_at else None,
        expires_at=utc(c.expires_at) if c.expires_at else None,
    )


def sent_envelope(c, name, recipient):
    return SentEnvelope(
        id=c.id, place_id=c.place_id, place_name=name, created_at=utc(c.created_at),
        recipient=recipient, expires_at=utc(c.expires_at),
    )


def active_delivery(uid):
    # User is the opposite party in both queries. Recheck current grants on every read.
    friends = select(Friendship.id).where(or_(
        (Friendship.user_low == uid) & (Friendship.user_high == User.id),
        (Friendship.user_high == uid) & (Friendship.user_low == User.id),
    ))
    blocks = select(Block.id).where(or_(
        (Block.blocker_id == uid) & (Block.blocked_id == User.id),
        (Block.blocked_id == uid) & (Block.blocker_id == User.id),
    ))
    return and_(
        Capsule.expires_at > now(), Place.scope == "public", Place.status == "active",
        User.status == "active", friends.exists(), ~blocks.exists(),
    )


def inbox(uid):
    return (
        select(Capsule, Place.name, User)
        .join(Place, Capsule.place_id == Place.id)
        .outerjoin(User, Capsule.sender_id == User.id)
        .where(
            Capsule.owner_id == uid, Capsule.dismissed_at.is_(None),
            or_(Capsule.sender_id.is_(None), active_delivery(uid)),
        )
    )


def outbox(uid):
    return (
        select(Capsule, Place.name, User)
        .join(Place, Capsule.place_id == Place.id)
        .join(User, Capsule.owner_id == User.id)
        .where(Capsule.sender_id == uid, active_delivery(uid))
    )


def locked(db, stmt, key):
    row = db.execute(stmt.where(Capsule.id == key).with_for_update(of=Capsule)).first()
    if not row:
        fail(404, "找不到这封信")
    return row


def record_return(db, record):
    # Only new records enter this hook. Editor times have minute precision. A footprint
    # made before consent must never be backfilled when the recipient accepts later.
    minute = utc(record.occurred_at).replace(second=59, microsecond=999999)
    accepted = and_(
        Capsule.accepted_at < record.created_at, Capsule.accepted_at <= minute,
        Capsule.expires_at > record.created_at, Capsule.dismissed_at.is_(None),
    )
    db.execute(update(Capsule).where(
        Capsule.owner_id == record.author_id, Capsule.place_id == record.location_id,
        Capsule.unlock_at.is_(None), Capsule.returned_at.is_(None),
        Capsule.created_at < record.created_at, Capsule.created_at <= minute,
        or_(Capsule.sender_id.is_(None), accepted),
    ).values(returned_at=record.created_at))


def cleanup_expired(db):
    expired = Capsule.expires_at <= now()
    db.execute(delete(Notification).where(
        Notification.kind == "capsule", Notification.target_id.in_(select(Capsule.id).where(expired)),
    ))
    db.execute(delete(Capsule).where(expired))


def revoke_pair(db, a, b):
    db.execute(delete(Capsule).where(Capsule.owner_id.in_([a, b]), Capsule.sender_id.in_([a, b])))


@router.get("")
def envelopes(db: DB, actor: Actor, place_id: str | None = None) -> list[Envelope]:
    stmt = inbox(actor.id)
    if place_id:
        stmt = stmt.where(Capsule.place_id == place_id)
    return [envelope(*row) for row in db.execute(stmt.order_by(Capsule.created_at.desc(), Capsule.id))]


@router.post("", status_code=201)
def seal(data: Seal, request: Request, db: DB, actor: Actor) -> Envelope:
    ticket = receipt(db, actor, request, data.model_dump())
    if ticket and ticket.resource_id:
        return envelope(*locked(db, inbox(actor.id), ticket.resource_id))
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


@router.get("/sent")
def sent(db: DB, actor: Actor) -> list[SentEnvelope]:
    stmt = outbox(actor.id).order_by(Capsule.created_at.desc(), Capsule.id)
    return [sent_envelope(*row) for row in db.execute(stmt)]


@router.post("/sent", status_code=201)
def send(data: CapsuleDelivery, request: Request, db: DB, actor: Actor) -> SentEnvelope:
    ticket = receipt(db, actor, request, data.model_dump())
    if ticket and ticket.resource_id:
        return sent_envelope(*locked(db, outbox(actor.id), ticket.resource_id))
    recipient = lock_pair(db, actor.id, data.recipient_id)
    if not is_friend(db, actor.id, recipient.id):
        fail(403, "只能给好友寄信")
    place = get_place(db, data.place_id)
    if place.kind != "place":
        fail(422, "请选择一个公开的具体地点")
    instant = now()
    c = Capsule(
        owner_id=recipient.id, sender_id=actor.id, place_id=place.id, letter=data.letter,
        created_at=instant, expires_at=instant + timedelta(days=data.days),
    )
    db.add(c)
    db.flush()
    if ticket:
        ticket.resource_id = c.id
    notify(db, recipient.id, actor.id, "capsule", c.id, "给你留了一封地点信，看看要不要收下")
    return sent_envelope(c, place.name, recipient)


@router.delete("/sent/{key}", status_code=204)
def recall(key: str, db: DB, actor: Actor):
    c, _, _ = locked(db, outbox(actor.id), key)
    db.execute(delete(Notification).filter_by(kind="capsule", target_id=c.id))
    db.delete(c)


@router.post("/{key}/accept")
def accept(key: str, db: DB, actor: Actor) -> Envelope:
    c, name, sender = locked(db, inbox(actor.id), key)
    if not sender:
        fail(409, "自己的信无需收下")
    if not c.accepted_at:
        c.accepted_at = now()
        db.execute(update(Notification).filter_by(
            kind="capsule", target_id=c.id, recipient_id=actor.id, read_at=None,
        ).values(read_at=c.accepted_at))
    return envelope(c, name, sender)


@router.post("/{key}/open")
def open_letter(key: str, db: DB, actor: Actor) -> Letter:
    c, _, _ = locked(db, inbox(actor.id), key)
    if not ready(c):
        fail(409, "这封信还没到开启的时候")
    if not c.opened_at:
        c.opened_at = now()
    return Letter(letter=c.letter)


@router.delete("/{key}", status_code=204)
def discard(key: str, db: DB, actor: Actor):
    c, _, sender = locked(db, inbox(actor.id), key)
    if not sender:
        db.delete(c)
        return
    # An empty envelope remains recallable so the sender cannot infer the recipient's choice.
    c.letter = ""
    c.dismissed_at = now()
    c.accepted_at = c.opened_at = c.returned_at = None
    db.execute(delete(Notification).filter_by(kind="capsule", target_id=c.id))
