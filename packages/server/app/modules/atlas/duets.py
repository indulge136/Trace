"""Exchange a pair of photos without revealing the first contribution early."""

from collections import defaultdict

from fastapi import APIRouter, Request
from sqlalchemy import delete, or_, select

from app.core import DB, Actor, Notification, fail, notify, now, receipt, uid, utc
from app.media import bind_media

from . import schemas as dto
from .access import access, partner_id, require, update, visible
from .models import Atlas, Duet, DuetFrame

router = APIRouter(prefix="/atlases/{aid}/duets")


def frames():
    return (
        select(DuetFrame)
        .join_from(DuetFrame, Duet, DuetFrame.duet_id == Duet.id)
        .join(Atlas, Atlas.id == Duet.atlas_id)
    )


def archived(actor):
    return frames().where(
        DuetFrame.author_id == actor.id,
        or_(Atlas.status == "ended", Duet.closed_at.is_not(None)),
    )


def readable(duet, author_id, viewer):
    return duet.closed_at is None and (author_id == viewer.id or duet.completed_at is not None)


def media_allowed(db, asset, viewer):
    if not viewer:
        return False
    row = db.execute(
        frames().add_columns(Duet, Atlas).where(
            DuetFrame.id == asset.target_id,
            DuetFrame.photo == asset.id,
            DuetFrame.author_id == asset.owner_id,
            Atlas.status == "active",
        )
    ).first()
    if not row:
        return False
    frame, duet, album = row
    return visible(db, album, viewer) and readable(duet, frame.author_id, viewer)


def shared_pages(db, album, actor):
    # Omit both the caption and the media identifier from the other person's
    # snapshot until the two contributions are committed together.
    rows = db.execute(
        select(Duet, DuetFrame)
        .join(DuetFrame)
        .where(Duet.atlas_id == album.id, Duet.closed_at.is_(None))
        .order_by(Duet.updated_at.desc(), Duet.id, DuetFrame.created_at)
    )
    shots = defaultdict(list)
    for duet, frame in rows:
        page = shots[duet]
        if readable(duet, frame.author_id, actor):
            page.append(dto.DuetFrame(author_id=frame.author_id, photo=frame.photo, caption=frame.caption))
    return [
        dto.AtlasDuet(
            id=d.id, version=d.version, sender_id=d.sender_id, prompt=d.prompt,
            created_at=utc(d.created_at), completed_at=utc(d.completed_at) if d.completed_at else None,
            frames=items,
        )
        for d, items in shots.items()
    ]


def attach(db, actor, duet, payload):
    frame = DuetFrame(id=uid(), duet_id=duet.id, author_id=actor.id, photo=payload.photo, caption=payload.caption)
    bind_media(db, actor, [payload.photo], "duet", frame.id)
    db.add(frame)
    db.flush()


def clear_notices(db, duet):
    db.execute(delete(Notification).filter_by(kind="duet", target_id=duet.id))


@router.post("")
def start(aid: str, payload: dto.DuetStart, db: DB, actor: Actor, request: Request):
    album = access(db, actor, aid, write=True)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    duet = Duet(atlas_id=album.id, sender_id=actor.id, prompt=payload.prompt)
    db.add(duet)
    db.flush()
    attach(db, actor, duet, payload)
    if ticket:
        ticket.resource_id = duet.id
    notify(db, partner_id(album, actor.id), actor.id, "duet", duet.id, "邀你同题一拍")
    return {"id": duet.id}


@router.put("/{did}")
def answer(aid: str, did: str, payload: dto.DuetPhoto, db: DB, actor: Actor, request: Request):
    album = access(db, actor, aid, write=True)
    duet = require(db.scalar(select(Duet).filter_by(id=did, atlas_id=album.id, closed_at=None)))
    if actor.id == duet.sender_id:
        fail(403, "请等对方交出照片")
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id == duet.id:
        return {"id": duet.id}
    if duet.completed_at:
        fail(409, "两张照片已经合在一起了")
    update(duet, request)
    attach(db, actor, duet, payload)
    duet.completed_at = now()
    if ticket:
        ticket.resource_id = duet.id
    clear_notices(db, duet)
    notify(db, duet.sender_id, actor.id, "duet", duet.id, "和你完成了同题一拍")
    return {"id": duet.id}


@router.delete("/{did}")
def withdraw(aid: str, did: str, db: DB, actor: Actor, request: Request):
    album = access(db, actor, aid, write=True)
    duet = require(db.scalar(select(Duet).filter_by(id=did, atlas_id=album.id)))
    if duet.closed_at is None:
        update(duet, request)
        duet.closed_at = now()
        clear_notices(db, duet)
    return {"id": duet.id}
