from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core import DB, Actor, MediaAsset, fail, notify, receipt
from app.media import bind_media, path_for

from . import duets
from . import schemas as dto
from .access import entry_query, for_item, partner_id, require, update
from .models import Atlas, DuetFrame, Entry, Stop

router = APIRouter()


def own(db, sid, actor):
    return db.scalar(select(Entry).filter_by(stop_id=sid, author_id=actor.id))


@router.put("/atlas-stops/{sid}/mine")
def contribute(
    sid: str, payload: dto.Contribution, db: DB, actor: Actor, request: Request
):
    trip, _ = for_item(db, actor, Stop, sid)
    entry = own(db, sid, actor)
    if not entry:
        entry = Entry(stop_id=sid, author_id=actor.id, version=0)
        db.add(entry)
        db.flush()
    update(entry, request)
    if payload.pick is not None and payload.pick not in payload.photos:
        fail(422, "代表照必须来自自己的照片")
    bind_media(db, actor, payload.photos, "atlas", entry.id)
    if trip.cover in entry.photos and trip.cover not in payload.photos:
        trip.cover = None
        trip.version += 1
    entry.photos = payload.photos
    entry.pick = payload.pick
    entry.caption = payload.caption
    if entry.photos or entry.caption:
        a = db.get(Atlas, trip.atlas_id)
        notify(db, partner_id(a, actor.id), actor.id, "atlas", a.id, "地图册有更新")
    return {"id": entry.id}


@router.post("/atlas-stops/{sid}/move")
def move(sid: str, payload: dto.Move, db: DB, actor: Actor, request: Request):
    trip, _ = for_item(db, actor, Stop, sid)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    if sid == payload.target_id or not db.scalar(
        select(Stop.id).filter_by(id=payload.target_id, trip_id=trip.id)
    ):
        fail(422, "请选择同行程内的另一站")
    src = require(own(db, sid, actor))
    update(src, request)
    target = own(db, payload.target_id, actor)
    if not target:
        target = Entry(stop_id=payload.target_id, author_id=actor.id, version=0)
        db.add(target)
        db.flush()
    if target.version != payload.target_version:
        fail(412, "目标页已更新，请重新选择")
    if not set(payload.photos).issubset(src.photos):
        fail(422, "只能移动自己的照片")
    src.photos = [key for key in src.photos if key not in payload.photos]
    if src.pick in payload.photos:
        src.pick = None
    target.photos = [*target.photos, *payload.photos]
    target.version += 1
    bind_media(db, actor, src.photos, "atlas", src.id)
    bind_media(db, actor, target.photos, "atlas", target.id)
    if ticket:
        ticket.resource_id = target.id
    return {"id": target.id}


def archived(actor):
    return entry_query().where(Entry.author_id == actor.id, Atlas.status == "ended")


@router.get("/atlas-archive")
def archive(db: DB, actor: Actor) -> list[dto.AtlasEntry]:
    entries = [
        dto.AtlasEntry.model_validate(e)
        for e in db.scalars(archived(actor).order_by(Entry.created_at.desc()))
        if e.photos or e.caption
    ]
    for frame in db.scalars(duets.archived(actor).order_by(DuetFrame.created_at.desc())):
        entries.append(dto.AtlasEntry(
            id=frame.id, author_id=frame.author_id, photos=[frame.photo], pick=frame.photo,
            caption=frame.caption, version=frame.version,
        ))
    return entries


def archive_item(db, actor, eid, *, write=False):
    for query, model, kind in ((archived, Entry, "atlas"), (duets.archived, DuetFrame, "duet")):
        statement = query(actor).where(model.id == eid)
        if write:
            statement = statement.with_for_update(of=model)
        entry = db.scalar(statement)
        if entry:
            return entry, kind
    fail(404, "这份投稿不可用")


@router.get("/atlas-archive/{eid}/{photo}")
def recover(eid: str, photo: str, db: DB, actor: Actor):
    entry, kind = archive_item(db, actor, eid)
    asset = require(
        db.scalar(
            select(MediaAsset).filter_by(
                id=photo, owner_id=actor.id, kind=kind, target_id=eid
            )
        )
    )
    photos = [entry.photo] if isinstance(entry, DuetFrame) else entry.photos
    if photo not in photos or not path_for(asset).is_file():
        fail(404, "图片不可用")
    return FileResponse(
        path_for(asset), media_type="image/webp", filename=photo + ".webp"
    )


@router.delete("/atlas-archive/{eid}")
def erase(eid: str, db: DB, actor: Actor, request: Request):
    entry, kind = archive_item(db, actor, eid, write=True)
    update(entry, request)
    bind_media(db, actor, [], kind, eid)
    db.delete(entry)
    return {"ok": True}
