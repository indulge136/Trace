"""Compact, owner-only journal for the life map and period recaps."""

from collections import defaultdict
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select

from app.core import Actor, DB, Place, Record, blocked_ids, utc
from app.modules.records import Recipient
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
def journal(db: DB, actor: Actor, after: str = "", limit: int = Query(400, ge=1, le=500)) -> JournalPage:
    rows = db.scalars(
        select(Record).where(Record.author_id == actor.id, Record.status == "active", Record.id > after)
        .order_by(Record.id).limit(limit + 1)
    ).all()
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
