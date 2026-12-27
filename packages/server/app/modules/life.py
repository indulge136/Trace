"""Compact, owner-only journal for the life map and period recaps."""

from collections import defaultdict
from datetime import date
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select

from app.core import Actor, DB, Place, Record, blocked_ids, fail, utc
from app.modules.records import Recipient, local_date_window
from app.modules.social.relationships import friend_list

router = APIRouter(tags=["个人足迹"])


class LifeLocation(BaseModel):
    id: str
    name: str
    city: str | None
    area: str | None
    lat: float | None
    lon: float | None


class LifeEntry(BaseModel):
    id: str
    kind: Literal["note", "review"]
    occurred_at: AwareDatetime
    body: str
    media_ids: list[str]
    topics: list[str]
    place: LifeLocation | None
    duration_minutes: int | None
    voice_ms: int | None
    shared_with: dict[str, str]


class JournalPage(BaseModel):
    items: list[LifeEntry]
    after: str | None


class CalendarDay(BaseModel):
    day: date
    count: int
    cover_id: str | None
    has_voice: bool


@router.get("/me/calendar")
def calendar_days(db: DB, actor: Actor, since: date, until: date) -> list[CalendarDay]:
    """Summarize the owner's local days, including entries without a map location."""
    if not 0 <= (until - since).days < 42:
        fail(422, "请选择连续 1 到 42 天")
    stmt = (
        select(Record.occurred_at, Record.timezone, Record.media_ids, Record.voice_ms)
        .where(Record.author_id == actor.id, Record.status == "active")
        .order_by(Record.occurred_at.desc(), Record.id)
    )
    stmt = local_date_window(stmt, since, until)
    days: dict[date, CalendarDay] = {}
    with db.execute(stmt.execution_options(yield_per=128)) as rows:
        for occurred, timezone, media_ids, voice_ms in rows:
            day = utc(occurred).astimezone(ZoneInfo(timezone)).date()
            if not since <= day <= until:
                continue
            if day not in days:
                days[day] = CalendarDay(day=day, count=0, cover_id=None, has_voice=False)
            entry = days[day]
            entry.count += 1
            if media_ids and not entry.cover_id:
                entry.cover_id = media_ids[0]
            if voice_ms:
                entry.has_voice = True
    return [days[day] for day in sorted(days)]


def locations(db, rows, owner):
    # Fetch the hierarchy one level at a time, including nested campus areas.
    places = {}
    pending = {r.location_id for r in rows if r.location_id}
    while pending:
        level = db.scalars(select(Place).where(
            Place.id.in_(pending), Place.status == "active",
            (Place.scope == "public") | (Place.owner_id == owner),
        )).all()
        places.update({p.id: p for p in level})
        pending = {p.parent_id for p in level if p.parent_id and p.parent_id not in places}

    result = {}
    for place_id in {row.location_id for row in rows} & places.keys():
        place = node = places[place_id]
        city = area = None
        seen = set()
        while node and node.id not in seen:
            seen.add(node.id)
            if node.kind == "city":
                city = node.name
            if node.kind == "area" and not area:
                area = node.name
            node = places.get(node.parent_id)
        result[place_id] = LifeLocation(
            id=place.id, name=place.name, city=city, area=area, lat=place.lat, lon=place.lon,
        )
    return result


@router.get("/me/life")
def journal(
    db: DB, actor: Actor, after: str = "", limit: int = Query(400, ge=1, le=500), place_id: str | None = None,
) -> JournalPage:
    stmt = select(Record).where(Record.author_id == actor.id, Record.status == "active", Record.id > after)
    if place_id is not None:
        # A revisit matches the owner's original location, never a shared city or a nearby address.
        stmt = stmt.where(Record.location_id == place_id)
    rows = db.scalars(stmt.order_by(Record.id).limit(limit + 1)).all()
    next_id = rows[limit - 1].id if len(rows) > limit else None
    rows = rows[:limit]
    places = locations(db, rows, actor.id)
    shared = defaultdict(dict)
    selected = [row.id for row in rows if row.current_visibility == "selected"]
    if selected:
        hidden = blocked_ids(db, actor)
        friends = {u.id: u.display_name for u in friend_list(db, actor.id) if u.id not in hidden}
        for link in db.scalars(select(Recipient).where(Recipient.record_id.in_(selected))):
            if link.user_id in friends:
                shared[link.record_id][link.user_id] = friends[link.user_id]
    return JournalPage(items=[
        LifeEntry(
            id=row.id, kind=row.kind, occurred_at=utc(row.occurred_at).astimezone(ZoneInfo(row.timezone)),
            body=row.body[:120], media_ids=row.media_ids, topics=[topic["name"] for topic in row.topics],
            place=places.get(row.location_id), duration_minutes=row.duration_minutes, voice_ms=row.voice_ms,
            shared_with=shared[row.id],
        )
        for row in rows
    ], after=next_id)
