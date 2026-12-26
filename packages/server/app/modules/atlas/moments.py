"""Two synchronized views of the same explicit, revocable shares."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import and_, func, or_, select

from app.core import DB, Actor, Place, Record, User, blocked, fail, is_friend, now, utc
from app.modules.records import Recipient, RoutePoint, route_caption, route_segments, visible_location
from app.modules.social.relationships import pair_key

from . import schemas as dto
from .access import access, partner_id
from .models import Atlas, Moment

router = APIRouter()


def shared(a, b, *columns):
    # Never join through location_id. Even the sender sees only the shared precision here.
    return (
        select(*columns)
        .select_from(Record)
        .join(Recipient, Recipient.record_id == Record.id)
        .where(
            Record.share_active,
            Record.visibility == "selected",
            Record.status == "active",
            or_(
                and_(Record.author_id == a, Recipient.user_id == b),
                and_(Record.author_id == b, Recipient.user_id == a),
            ),
        )
    )


def entries(a, b, space):
    return (
        shared(a, b, Record, Recipient, Place, Moment.recipient_id)
        .outerjoin(Place, Record.display_location_id == Place.id)
        .outerjoin(Moment, and_(Moment.atlas_id == space, Moment.recipient_id == Recipient.id))
    )


def project(zone, record, grant, place, saved):
    location = visible_location(place) or {}
    precise = location.get("kind") == "place"
    return dto.SharedMoment(
        id=record.id,
        author_id=record.author_id,
        occurred_at=utc(record.occurred_at).astimezone(zone),
        expires_at=utc(record.expires_at) if record.expires_at else None,
        body=route_caption(record.body, record.voice_ms),
        media_id=record.media_ids[0] if record.media_ids else None,
        saved=saved is not None,
        reaction=grant.reaction,
        name=location.get("name"),
        place_id=location.get("id") if precise else None,
        lat=location.get("lat") if precise else None,
        lon=location.get("lon") if precise else None,
    )


@router.get("/pair-days/{uid}")
def pair_day(uid: str, db: DB, actor: Actor, day: date | None = None) -> dto.PairDay:
    partner = db.get(User, uid)
    if (not partner or partner.status != "active" or not is_friend(db, actor.id, uid)
            or blocked(db, actor.id, uid)):
        fail(404, "暂时无法查看双方的分享")
    zone = ZoneInfo(actor.timezone)
    space = db.scalar(select(Atlas.id).filter_by(pair_key=pair_key(actor.id, uid), status="active"))
    times = shared(actor.id, uid, Record.occurred_at)
    if day is None:
        latest = db.scalar(times.order_by(Record.occurred_at.desc()).limit(1))
        day = utc(latest or now()).astimezone(zone).date()
    if day in (date.min, date.max):
        fail(422, "请选择有效日期")
    # Consistent instants across time zones and 23/25-hour calendar days.
    start = utc(datetime.combine(day, time.min, zone))
    end = utc(datetime.combine(day + timedelta(days=1), time.min, zone))
    before = db.scalar(times.where(Record.occurred_at < start).order_by(Record.occurred_at.desc()).limit(1))
    after = db.scalar(times.where(Record.occurred_at >= end).order_by(Record.occurred_at).limit(1))
    rows = (
        entries(actor.id, uid, space)
        .where(Record.occurred_at >= start, Record.occurred_at < end)
        .order_by(Record.occurred_at, Record.id)
    )
    items = [project(zone, *row) for row in db.execute(rows)]
    segments = []
    for user_id in (actor.id, uid):
        points = [
            RoutePoint(**m.model_dump(include=set(RoutePoint.model_fields)))
            for m in items if m.author_id == user_id and m.lat is not None and m.lon is not None
        ]
        segments.extend(route_segments(db, points))
    return dto.PairDay(
        partner=partner, atlas_id=space, day=day,
        previous=utc(before).astimezone(zone).date() if before else None,
        following=utc(after).astimezone(zone).date() if after else None,
        moments=items, segments=segments,
    )


def album_memories(db, album, actor):
    other = partner_id(album, actor.id)
    zone = ZoneInfo(actor.timezone)
    # Only the most recent share per person/place and the bookmarked records need content.
    latest = shared(
        actor.id, other, Recipient.id,
        func.row_number().over(
            partition_by=(Record.author_id, Record.display_location_id),
            order_by=(Record.occurred_at.desc(), Record.id),
        ).label("rank"),
    ).where(Record.display_location_id.is_not(None)).subquery()
    query = (
        entries(actor.id, other, album.id)
        .outerjoin(latest, latest.c.id == Recipient.id)
        .where(or_(latest.c.rank == 1, Moment.recipient_id.is_not(None)))
        .order_by(Record.occurred_at.desc(), Record.id)
    )
    saved = []
    places = {}
    for row in db.execute(query):
        item = project(zone, *row)
        if item.saved:
            saved.append(item)
        if item.place_id and item.lat is not None and item.lon is not None:
            places.setdefault(item.place_id, {}).setdefault(item.author_id, item)
    crossings = [(pair[actor.id], pair[other]) for pair in places.values() if len(pair) == 2]
    return saved, crossings


@router.put("/atlases/{aid}/moments/{rid}")
def remember(aid: str, rid: str, payload: dto.Wish, db: DB, actor: Actor):
    album = access(db, actor, aid, write=True)
    query = shared(actor.id, partner_id(album, actor.id), Recipient.id).where(Record.id == rid)
    grant = db.scalar(query.with_for_update(of=Recipient))
    if not grant:
        fail(404, "这条分享已不可用")
    item = db.get(Moment, (aid, grant))
    if payload.wanted and not item:
        db.add(Moment(atlas_id=aid, recipient_id=grant))
    elif not payload.wanted and item:
        db.delete(item)
    return {"id": rid}
