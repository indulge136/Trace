from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.core import DB, Actor, fail, now, receipt, utc
from app.media import bind_media

from . import schemas as dto
from .access import access, for_item, for_trip, require, update
from .models import Entry, Plan, Spot, Stop, Trip
from .views import snapshot

router = APIRouter()


def validate_dates(data):
    if data.start > data.end:
        fail(422, "结束日期不能早于开始日期")


def in_trip(trip, day):
    if not trip.start <= day <= trip.end:
        fail(422, "日期超出行程范围，请先调整行程日期")


def spot_for(db, trip, pid):
    return require(db.scalar(select(Spot).filter_by(id=pid, atlas_id=trip.atlas_id)))


def create(db, ticket, item):
    db.add(item)
    db.flush()
    if ticket:
        ticket.resource_id = item.id
    return {"id": item.id}


@router.post("/atlases/{aid}/trips")
def new_trip(aid: str, payload: dto.TripInput, db: DB, actor: Actor, request: Request):
    access(db, actor, aid, write=True)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    validate_dates(payload)
    return create(db, ticket, Trip(atlas_id=aid, **payload.model_dump()))


@router.patch("/atlas-trips/{tid}")
def edit_trip(tid: str, payload: dto.TripInput, db: DB, actor: Actor, request: Request):
    trip = for_trip(db, actor, tid)
    update(trip, request)
    validate_dates(payload)
    for day in db.scalars(
        select(Plan.day)
        .where(Plan.trip_id == tid, Plan.status != "removed")
        .union(select(Stop.day).filter_by(trip_id=tid))
    ):
        in_trip(payload, day)
    trip.title, trip.start, trip.end = payload.title, payload.start, payload.end
    return {"id": tid}


@router.get("/atlas-trips/{tid}/book")
def book(tid: str, db: DB, actor: Actor) -> dto.AtlasBook:
    trip = for_trip(db, actor, tid, False)
    return next(t for t in snapshot(db, trip.atlas_id).trips if t.id == tid)


def next_position(db, tid):
    return 1 + (
        db.scalar(
            select(Plan.position)
            .filter_by(trip_id=tid)
            .order_by(Plan.position.desc())
            .limit(1)
        )
        or 0
    )


@router.post("/atlas-trips/{tid}/plans")
def plan(tid: str, payload: dto.PlanInput, db: DB, actor: Actor, request: Request):
    trip = for_trip(db, actor, tid)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    spot_for(db, trip, payload.place_id)
    in_trip(trip, payload.day)
    if payload.source_id is not None:
        old = require(
            db.scalar(
                select(Plan)
                .join(Trip)
                .where(Trip.atlas_id == trip.atlas_id, Plan.id == payload.source_id)
            )
        )
        if (
            old.trip_id == tid
            or old.day >= payload.day
            or old.place_id != payload.place_id
            or old.status != "missed"
            or old.decision != "keep"
        ):
            fail(422, "请选择更早行程中同一地点的保留书签")
        if db.scalar(select(Plan.id).filter_by(source_id=old.id)):
            fail(409, "这枚书签已加入其他行程")
    return create(
        db,
        ticket,
        Plan(trip_id=tid, position=next_position(db, tid), **payload.model_dump()),
    )


def mark_missed(plan, decision, reason="", alternative_id=None):
    plan.status = "missed"
    plan.decision = decision
    plan.reason = reason
    plan.alternative_id = alternative_id


@router.patch("/atlas-plans/{pid}")
def revise(pid: str, payload: dto.Revision, db: DB, actor: Actor, request: Request):
    trip, p = for_item(db, actor, Plan, pid)
    update(p, request)
    if p.status in ("visited", "removed"):
        fail(409, "已到访的计划需先撤销打卡，已移出的不能再编辑")
    day = payload.day or p.day
    in_trip(trip, day)
    if p.source_id and day <= db.get(Plan, p.source_id).day:
        fail(422, "新日期需晚于原书签")
    onward = db.scalar(select(Plan).filter_by(source_id=p.id))
    if onward and (
        payload.status != "missed" or payload.decision != "keep" or day >= onward.day
    ):
        fail(409, "这枚书签已关联后续行程，请先移出后续安排")
    if day != p.day:
        p.position = next_position(db, p.trip_id)
    p.day = day
    if payload.status == "missed":
        if payload.alternative_id is not None:
            require(
                db.scalar(
                    select(Stop).filter_by(id=payload.alternative_id, trip_id=p.trip_id)
                )
            )
        mark_missed(p, payload.decision, payload.reason, payload.alternative_id)
    else:
        p.status = payload.status
        p.decision, p.reason, p.alternative_id = "later", "", None
        if p.status == "removed":
            p.source_id = None
    return {"id": p.id}


@router.put("/atlas-trips/{tid}/order")
def reorder(tid: str, payload: dto.Order, db: DB, actor: Actor):
    trip = for_trip(db, actor, tid)
    in_trip(trip, payload.day)
    items = {
        p.id: p
        for p in db.scalars(
            select(Plan).where(
                Plan.trip_id == tid, Plan.day == payload.day, Plan.status != "removed"
            )
        )
    }
    if (
        len(payload.ids) != len(items)
        or set(payload.ids) != set(items)
        or payload.versions != [items[k].version for k in payload.ids]
    ):
        fail(412, "行程有更新，请刷新后重新排序")
    for index, key in enumerate(payload.ids):
        items[key].position = index
        items[key].version += 1
    return {"id": tid}


@router.post("/atlas-trips/{tid}/stops")
def arrive(tid: str, payload: dto.AtlasCheckIn, db: DB, actor: Actor, request: Request):
    trip = for_trip(db, actor, tid)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    spot_for(db, trip, payload.place_id)
    try:
        day = payload.at.astimezone(ZoneInfo(payload.timezone)).date()
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        fail(422, "请选择有效时区")
    in_trip(trip, day)
    if payload.at > now():
        fail(422, "不能提前记录未来的到访")
    if payload.plan_id is not None:
        p = require(
            db.scalar(
                select(Plan).filter_by(
                    id=payload.plan_id, trip_id=tid, place_id=payload.place_id
                )
            )
        )
        if p.status == "visited":
            sid = require(db.scalar(select(Stop.id).filter_by(plan_id=p.id)))
            if ticket:
                ticket.resource_id = sid
            return {"id": sid}
        if p.status != "pending":
            fail(409, "请先将计划恢复为待确认")
        if p.source_id and day <= db.get(Plan, p.source_id).day:
            fail(422, "到访日期需晚于原书签")
        p.status = "visited"
        p.version += 1
    if not payload.another and db.scalar(
        select(Stop.id).filter_by(trip_id=tid, day=day, place_id=payload.place_id)
    ):
        fail(409, "这天已有同一地点，请补充原站或确认另一次到访", "DUPLICATE_STOP")
    stop = Stop(
        trip_id=tid,
        day=day,
        at=utc(payload.at),
        place_id=payload.place_id,
        timezone=payload.timezone,
        plan_id=payload.plan_id,
    )
    return create(db, ticket, stop)


@router.delete("/atlas-stops/{sid}")
def undo(sid: str, db: DB, actor: Actor, request: Request):
    trip, s = for_item(db, actor, Stop, sid)
    update(s, request)
    for e in db.scalars(select(Entry).filter_by(stop_id=sid)):
        if e.author_id != actor.id and (e.photos or e.caption):
            fail(409, "对方已投稿，请对方先撤回内容")
        if e.author_id == actor.id:
            if trip.cover in e.photos:
                trip.cover = None
                trip.version += 1
            bind_media(db, actor, [], "atlas", e.id)
        db.delete(e)
    if s.plan_id:
        p = db.get(Plan, s.plan_id)
        p.status = "pending"
        p.version += 1
    for p in db.scalars(select(Plan).filter_by(alternative_id=sid)):
        p.alternative_id = None
        p.version += 1
    db.flush()
    db.delete(s)
    db.flush()
    if not db.scalar(select(Stop.id).filter_by(trip_id=trip.id)):
        trip.finished = False
        trip.cover = None
        trip.version += 1
    return {"id": sid}


@router.post("/atlas-trips/{tid}/finish")
def finish(tid: str, payload: dto.Finish, db: DB, actor: Actor, request: Request):
    trip = for_trip(db, actor, tid)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": tid}
    update(trip, request)
    if not db.scalar(select(Stop.id).filter_by(trip_id=tid)):
        fail(422, "请先记录一次真实到访")
    if payload.cover is not None and not any(
        payload.cover in photos
        for photos in db.scalars(
            select(Entry.photos).join(Stop).where(Stop.trip_id == tid)
        )
    ):
        fail(422, "请选择本次旅行中的照片")
    for pid, version in payload.keep.items():
        p = require(db.scalar(select(Plan).filter_by(id=pid, trip_id=tid)))
        if p.status != "pending" or p.version != version:
            fail(412, "计划已更新，请重新确认")
        mark_missed(p, "keep")
        p.version += 1
    trip.cover = payload.cover
    trip.finished = True
    if ticket:
        ticket.resource_id = tid
    return {"id": tid}
