"""Personal day replay and explicitly shared memories in a joint atlas."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import and_, case, func, or_, select

from app.core import DB, Actor, Place, Record, User, blocked, fail, is_friend, now, utc
from app.modules.records import Recipient, RoutePoint, route_caption, route_segments, visible_location
from app.modules.social.relationships import pair_key

from . import schemas as dto
from .access import access, partner_id
from .models import Atlas, Moment

router = APIRouter()


def pair_grant(a, b):
    # Match just the recipient in this pair, including for a post sent to several friends.
    return and_(
        Recipient.record_id == Record.id,
        Record.share_active,
        Record.visibility == "selected",
        or_(
            and_(Record.author_id == a, Recipient.user_id == b),
            and_(Record.author_id == b, Recipient.user_id == a),
        ),
    )


def shared(a, b, *columns):
    return (
        select(*columns)
        .select_from(Record)
        .join(Recipient, pair_grant(a, b))
        .where(Record.status == "active")
    )


def replay_rows(viewer, friend, *columns):
    # My entire journal is available in my own replay. Only an active grant from
    # this friend can add their precise timestamp to the same timeline.
    return (
        select(*columns)
        .select_from(Record)
        .outerjoin(Recipient, pair_grant(viewer, friend))
        .where(
            Record.status == "active",
            Record.author_id.in_([viewer, friend]),
            or_(Record.author_id == viewer, Recipient.id.is_not(None)),
        )
    )


def entries(a, b, space):
    return (
        shared(a, b, Record, Recipient, Place, Moment.recipient_id)
        .outerjoin(Place, Record.display_location_id == Place.id)
        .outerjoin(Moment, and_(Moment.atlas_id == space, Moment.recipient_id == Recipient.id))
    )


def project(zone, record, grant, place, saved, *, viewer_id=None):
    owner = viewer_id if record.author_id == viewer_id else None
    location = visible_location(place, owner) or {}
    precise = location.get("kind") == "place"
    return dto.SharedMoment(
        id=record.id,
        author_id=record.author_id,
        occurred_at=utc(record.occurred_at).astimezone(zone),
        expires_at=utc(record.expires_at) if grant and record.expires_at else None,
        body=route_caption(record.body, record.voice_ms),
        media_id=record.media_ids[0] if record.media_ids else None,
        saved=saved is not None,
        shared_in_pair=grant is not None,
        place_shared=bool(grant and precise and place.id == record.display_location_id and place.scope == "public"),
        reaction=grant.reaction if grant else None,
        name=location.get("name"),
        place_id=location.get("id") if precise else None,
        lat=location.get("lat") if precise else None,
        lon=location.get("lon") if precise else None,
    )


def replay_partner(db, actor, uid):
    partner = db.get(User, uid)
    if (not partner or partner.status != "active" or not is_friend(db, actor.id, uid)
            or blocked(db, actor.id, uid)):
        fail(404, "暂时无法查看双方的分享")
    return partner


def replay_window(since, until, zone):
    if since <= date.min or until >= date.max or not 0 <= (until - since).days < 42:
        fail(422, "请选择连续 1 到 42 天")
    # Midnight boundaries follow the viewer's clock, including 23/25-hour calendar days.
    start = utc(datetime.combine(since, time.min, zone))
    end = utc(datetime.combine(until + timedelta(days=1), time.min, zone))
    return start, end


@router.get("/pair-days/{uid}/calendar")
def pair_calendar(uid: str, since: date, until: date, db: DB, actor: Actor) -> list[dto.PairCalendarDay]:
    replay_partner(db, actor, uid)
    zone = ZoneInfo(actor.timezone)
    start, end = replay_window(since, until, zone)
    query = (
        replay_rows(actor.id, uid, Record.author_id, Record.occurred_at, Record.media_ids, Record.expires_at)
        .where(Record.occurred_at >= start, Record.occurred_at < end)
        .order_by(Record.occurred_at.desc(), Record.id)
    )
    days: dict[date, dto.PairCalendarDay] = {}
    with db.execute(query.execution_options(yield_per=128)) as rows:
        for author, occurred, photos, expires in rows:
            day = utc(occurred).astimezone(zone).date()
            if day not in days:
                days[day] = dto.PairCalendarDay(day=day)
            summary = days[day]
            if author == actor.id:
                summary.own_count += 1
                if photos and not summary.own_photo:
                    summary.own_photo = photos[0]
            else:
                summary.friend_count += 1
                if photos and not summary.friend_photo:
                    summary.friend_photo = photos[0]
                if expires and (not summary.expires_at or utc(expires) < summary.expires_at):
                    summary.expires_at = utc(expires)
    return [days[d] for d in sorted(days)]


@router.get("/pair-days/{uid}")
def pair_day(uid: str, db: DB, actor: Actor, day: date | None = None) -> dto.PairDay:
    partner = replay_partner(db, actor, uid)
    zone = ZoneInfo(actor.timezone)
    space = db.scalar(select(Atlas.id).filter_by(pair_key=pair_key(actor.id, uid), status="active"))
    times = replay_rows(actor.id, uid, Record.occurred_at)
    if day is None:
        # Start on the latest shared day, even if I have a newer private entry.
        recent = times.order_by(Record.occurred_at.desc()).limit(1)
        latest = db.scalar(recent.where(Recipient.id.is_not(None))) or db.scalar(recent)
        day = utc(latest or now()).astimezone(zone).date()
    start, end = replay_window(day, day, zone)
    before = db.scalar(times.where(Record.occurred_at < start).order_by(Record.occurred_at.desc()).limit(1))
    after = db.scalar(times.where(Record.occurred_at >= end).order_by(Record.occurred_at).limit(1))
    location_id = case((Record.author_id == actor.id, Record.location_id), else_=Record.display_location_id)
    rows = (
        replay_rows(actor.id, uid, Record, Recipient, Place, Moment.recipient_id)
        .outerjoin(Place, location_id == Place.id)
        .outerjoin(Moment, and_(Moment.atlas_id == space, Moment.recipient_id == Recipient.id))
        .where(Record.occurred_at >= start, Record.occurred_at < end)
        .order_by(Record.occurred_at, Record.id)
    )
    items = [project(zone, *row, viewer_id=actor.id) for row in db.execute(rows)]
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
def remember(aid: str, rid: str, payload: dto.MomentSelection, db: DB, actor: Actor):
    album = access(db, actor, aid, write=True)
    ids = [rid]
    if payload.paired_with:
        if not payload.wanted or payload.paired_with == rid:
            fail(422, "请选择两条不同的足迹一起收录")
        ids.append(payload.paired_with)
    # Validate both active grants before saving either. Store only the existing
    # per-recipient references so a revoked share disappears from the album.
    query = (
        shared(actor.id, partner_id(album, actor.id), Recipient.id, Record.author_id, Record.occurred_at)
        .where(Record.id.in_(ids))
        .order_by(Recipient.id)
        .with_for_update(of=Recipient)
    )
    rows = db.execute(query).all()
    if len(rows) != len(ids):
        fail(404, "这条分享已不可用")
    if len(rows) == 2:
        first, second = rows
        gap = abs(utc(first.occurred_at) - utc(second.occurred_at))
        if first.author_id == second.author_id or gap > timedelta(hours=1):
            fail(422, "请选择一小时内双方各自分享的一条足迹")
    for grant, _, _ in rows:
        item = db.get(Moment, (aid, grant))
        if payload.wanted and not item:
            db.add(Moment(atlas_id=aid, recipient_id=grant))
        elif not payload.wanted and item:
            db.delete(item)
    return {"id": rid}
