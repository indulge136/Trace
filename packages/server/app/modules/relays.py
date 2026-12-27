"""A photo relay is an index of public notes, never a second copy of their content."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, delete, func, select
from sqlalchemy.orm import Mapped, load_only, mapped_column

from app.core import (
    DB, Actor, Base, Entity, Notification, Place, Record, User, Viewer,
    blocked_ids, fail, get_place, notify, page, receipt, utc,
)
from app.modules.atlas.schemas import Person
from app.modules.records import Input, can_read, owned, publication_time, write
from app.modules.social.relationships import lock_pair

router = APIRouter(tags=["街角接力"])


class PhotoRelay(Entity, Base):
    __tablename__ = "photo_relays"
    source_id: Mapped[str] = mapped_column(ForeignKey("records.id"), unique=True)
    prompt: Mapped[str]


class RelayFrame(Base):
    __tablename__ = "relay_frames"
    # Including the original in this table enforces a single relay per public post.
    record_id: Mapped[str] = mapped_column(ForeignKey("records.id"), primary_key=True)
    relay_id: Mapped[str] = mapped_column(ForeignKey("photo_relays.id", ondelete="CASCADE"), index=True)


class RelayStart(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=48)
    version: int


class RelayShot(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    place_id: str
    image_id: str
    body: str = Field("", max_length=300)
    timezone: str = "Asia/Shanghai"
    share_duration: Literal["30m", "2h", "tonight", "24h"] | None = None


class RelayResult(BaseModel):
    id: str
    record_id: str


class RelayBadge(BaseModel):
    id: str
    source_id: str
    prompt: str
    photos: int
    contributors: int
    expires_at: datetime | None


class RelayPicture(BaseModel):
    id: str
    author: Person
    image_id: str
    body: str
    published_at: datetime
    expires_at: datetime | None


class RelayAlbum(RelayBadge):
    place_id: str
    place_name: str
    items: list[RelayPicture]
    next_cursor: str | None


def visible_relays(db, viewer, *, relay_id=None, record_ids=None, hidden=None):
    """Use the same visible frames for feed counts, the viewer and notification links."""
    hidden = blocked_ids(db, viewer) if hidden is None else hidden
    stmt = (
        select(PhotoRelay, Record, User, Place)
        .join_from(PhotoRelay, RelayFrame, RelayFrame.relay_id == PhotoRelay.id)
        .join(Record, Record.id == RelayFrame.record_id)
        .join(User, User.id == Record.author_id)
        .join(Place, Place.id == Record.display_location_id)
        .where(
            Record.status == "active", Record.kind == "note", Record.visibility == "public",
            Record.share_active, Record.location_id == Record.display_location_id,
            User.status == "active", User.id.not_in(hidden), Place.kind == "place",
            Place.status == "active", Place.scope == "public",
        )
        .options(load_only(User.id, User.display_name, User.handle, User.avatar_id), load_only(Place.id, Place.name))
    )
    if relay_id is not None:
        stmt = stmt.where(PhotoRelay.id == relay_id).order_by(
            (Record.id != PhotoRelay.source_id), func.coalesce(Record.shared_at, Record.created_at), Record.id,
        )
    else:
        stmt = stmt.where(PhotoRelay.id.in_(
            select(RelayFrame.relay_id).where(RelayFrame.record_id.in_(record_ids))
        )).options(load_only(Record.id, Record.media_ids, Record.author_id, Record.expires_at))

    groups = {}
    for relay, record, author, place in db.execute(stmt):
        if record.media_ids:
            groups.setdefault(relay, {})[record.id] = (record, author, place)
    for relay, frames in groups.items():
        # An invisible original makes the whole thread unavailable. A participant's
        # post may still be read independently with its own current permission.
        if relay.source_id not in frames:
            continue
        source, _, location = frames[relay.source_id]
        pictures = [frame for frame in frames.values() if frame[2].id == location.id]
        badge = RelayBadge(
            id=relay.id, source_id=source.id, prompt=relay.prompt, photos=len(pictures),
            contributors=len({author.id for _, author, _ in pictures}),
            expires_at=utc(source.expires_at) if source.expires_at else None,
        )
        yield badge, pictures, location


def badges(db, viewer, records, hidden=None):
    ids = {r.id for r in records if r.kind == "note" and r.display_location_id and r.media_ids}
    if not ids:
        return {}
    result = {}
    for badge, pictures, _ in visible_relays(db, viewer, record_ids=ids, hidden=hidden):
        info = badge.model_dump()
        for row, _, _ in pictures:
            if row.id in ids:
                result[row.id] = info
    return result


def picture(record, author):
    return RelayPicture(
        id=record.id, author=author, image_id=record.media_ids[0], body=record.body,
        published_at=publication_time(record),
        expires_at=utc(record.expires_at) if record.expires_at else None,
    )


@router.get("/relays/{key}")
def album(key: str, db: DB, viewer: Viewer, cursor: str | None = None, limit: int = 40) -> RelayAlbum:
    result = next(visible_relays(db, viewer, relay_id=key), None)
    if not result:
        fail(404, "接力已结束或暂时无法查看")
    badge, frames, place = result
    items = [picture(record, author) for record, author, _ in frames]
    return RelayAlbum(
        **badge.model_dump(), place_id=place.id, place_name=place.name,
        **page(items, cursor, limit, filters={"relay": key}),
    )


def check_source(db, source, viewer):
    if not can_read(db, source, viewer, public=True):
        fail(404, "这条公开足迹已不可用")
    if source.kind != "note" or not source.media_ids or not source.display_location_id:
        fail(422, "请用带照片和具体地点的公开足迹发起接力")
    place = get_place(db, source.display_location_id)
    if place.kind != "place" or place.id != source.location_id:
        fail(422, "接力需要公开展示一个具体地点")
    return place


def begin_relay(db, record, prompt):
    relay = PhotoRelay(source_id=record.id, prompt=prompt)
    db.add(relay)
    db.flush()
    db.add(RelayFrame(relay_id=relay.id, record_id=record.id))
    return relay


@router.post("/records/{key}/relay", status_code=201)
def start(key: str, data: RelayStart, db: DB, actor: Actor, request: Request) -> RelayResult:
    ticket = receipt(db, actor, request, data.model_dump())
    if ticket and ticket.resource_id:
        return RelayResult(id=ticket.resource_id, record_id=key)
    source = owned(db, key, actor)
    check_source(db, source, actor)
    if source.version != data.version:
        fail(412, "足迹已更新，请刷新后再发起接力")
    if db.get(RelayFrame, source.id):
        if badges(db, actor, [source]):
            fail(409, "这条足迹已经在接力中")
        # The old host's publication may have expired while this participant's note is still public.
        detach(db, source.id)
        db.flush()
    relay = begin_relay(db, source, data.prompt)
    if ticket:
        ticket.resource_id = relay.id
    return RelayResult(id=relay.id, record_id=key)


@router.post("/relays/{key}/frames", status_code=201)
def contribute(key: str, data: RelayShot, db: DB, actor: Actor, request: Request) -> RelayResult:
    ticket = receipt(db, actor, request, data.model_dump())
    if ticket and ticket.resource_id:
        return RelayResult(id=key, record_id=ticket.resource_id)
    source = db.scalar(
        select(Record).join(PhotoRelay, Record.id == PhotoRelay.source_id)
        .where(PhotoRelay.id == key).with_for_update(of=Record)
    )
    if not source:
        fail(404, "这场接力已结束")
    if actor.id != source.author_id:
        lock_pair(db, actor.id, source.author_id)
    place = check_source(db, source, actor)
    if data.place_id != place.id:
        fail(409, "接力地点已变化，请刷新后重新确认")
    if not db.get(PhotoRelay, key, with_for_update=True):
        fail(404, "这场接力已结束")
    record = write(db, actor, Input(
        kind="note", body=data.body, media_ids=[data.image_id], timezone=data.timezone,
        visibility="public", location_id=place.id, display_location_id=place.id,
        share_duration=data.share_duration,
    ))
    db.add(RelayFrame(relay_id=key, record_id=record.id))
    if ticket:
        ticket.resource_id = record.id
    notify(db, source.author_id, actor.id, "relay", record.id, "为你的街角接力添了一张照片")
    return RelayResult(id=key, record_id=record.id)


def detach(db, record_id):
    """Remove the link, never another author's post. Called under the record lock."""
    relay = db.scalar(select(PhotoRelay).join(RelayFrame).filter(RelayFrame.record_id == record_id))
    if not relay:
        return
    root = relay.source_id == record_id
    frames = select(RelayFrame.record_id).where(RelayFrame.relay_id == relay.id)
    if not root:
        frames = frames.where(RelayFrame.record_id == record_id)
    db.execute(delete(Notification).where(Notification.kind == "relay", Notification.target_id.in_(frames)))
    if root:
        db.delete(relay)
    else:
        db.execute(delete(RelayFrame).filter_by(record_id=record_id))


def disconnect(db, a, b):
    # Blocked accounts must not be joined by an old relay even in a third viewer's feed.
    for author, guest in ((a, b), (b, a)):
        roots = select(PhotoRelay.id).join(Record, PhotoRelay.source_id == Record.id).where(Record.author_id == author)
        shots = select(Record.id).where(Record.author_id == guest)
        db.execute(delete(RelayFrame).where(RelayFrame.relay_id.in_(roots), RelayFrame.record_id.in_(shots)))


@router.delete("/relays/{key}/frames/{record_id}", status_code=204)
def remove_frame(key: str, record_id: str, db: DB, actor: Actor):
    row = db.get(Record, record_id, with_for_update=True)
    relay = db.get(PhotoRelay, key)
    frame = db.get(RelayFrame, record_id)
    if not row or not relay or not frame or frame.relay_id != key:
        fail(404, "这张照片已经离开接力")
    if actor.id not in (row.author_id, db.get(Record, relay.source_id).author_id):
        fail(403, "只能移除自己的照片或管理自己发起的接力")
    detach(db, record_id)
