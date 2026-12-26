"""Match explicitly selected, unchanged records inside a single active atlas."""
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import case, select

from app.core import DB, Actor, Place, Record, fail, utc

from .access import access, partner_id, update
from .models import OverlapGrant
from .schemas import Input

router = APIRouter(prefix="/atlases/{aid}/overlap")


class Selection(Input):
    choices: dict[str, StrictInt] = Field(min_length=1, max_length=100)


class Candidate(BaseModel):
    id: str
    version: int
    name: str
    day: date
    private: bool
    selected: bool


class SharedPlace(BaseModel):
    id: str
    name: str
    lat: float | None
    lon: float | None
    mine: date
    theirs: date


class Overlap(BaseModel):
    version: int
    candidates: list[Candidate]
    enabled: bool
    partner_enabled: bool
    matches: list[SharedPlace]


def eligible(user):
    # Match record_dict's effective version even before an expired share is settled on edit.
    active = Record.share_active
    version = Record.version + case((active, 0), else_=1)
    public = (
        active & (Record.visibility == "public")
        & Record.display_location_id.is_not_distinct_from(Record.location_id)
    )
    return (
        select(Record.id, version, Record.occurred_at, Record.timezone, public, Place)
        .join(Place, Record.location_id == Place.id)
        .where(Record.author_id == user, Record.status == "active",
               Place.scope == "public", Place.status == "active", Place.kind == "place")
        .order_by(Record.occurred_at.desc(), Record.id)
    )


def grant(db, aid, user):
    return db.scalar(select(OverlapGrant).filter_by(atlas_id=aid, user_id=user))


def result(db, atlas, user):
    other = partner_id(atlas, user)
    mine, theirs = grant(db, atlas.id, user), grant(db, atlas.id, other)
    choices = mine.choices if mine else {}
    partner = theirs.choices if theirs else {}
    candidates, shared = [], []
    days = {}
    for rid, version, stamp, zone, public, place in db.execute(eligible(user)):
        selected = choices.get(rid) == version
        day = utc(stamp).astimezone(ZoneInfo(zone)).date()
        candidates.append(Candidate(
            id=rid, version=version, name=place.name, day=day,
            private=not public, selected=selected,
        ))
        if selected:
            days[place.id] = min(day, days.get(place.id, day))

    # Only the first chosen calendar day per common place is projected to the other member.
    if days and partner:
        theirs_by_place = {}
        stmt = eligible(other).where(Record.id.in_(partner), Place.id.in_(days))
        for rid, version, stamp, zone, _, place in db.execute(stmt):
            if partner[rid] == version:
                day = utc(stamp).astimezone(ZoneInfo(zone)).date()
                prev = theirs_by_place.get(place.id)
                if not prev or day < prev.theirs:
                    theirs_by_place[place.id] = SharedPlace(
                        id=place.id, name=place.name, lat=place.lat, lon=place.lon,
                        mine=days[place.id], theirs=day,
                    )
        shared = sorted(theirs_by_place.values(), key=lambda p: max(p.mine, p.theirs))
    return Overlap(version=mine.version if mine else 0, candidates=candidates,
                   enabled=bool(choices), partner_enabled=bool(partner), matches=shared)


@router.get("")
def read(aid: str, db: DB, actor: Actor) -> Overlap:
    return result(db, access(db, actor, aid), actor.id)


def replace(db, actor, aid, request, choices):
    atlas = access(db, actor, aid, write=True)
    row = grant(db, aid, actor.id)
    if row:
        update(row, request)
    else:
        if request.headers.get("if-match") != "0":
            fail(412, "请刷新后重试")
        row = OverlapGrant(atlas_id=aid, user_id=actor.id)
        db.add(row)
    row.choices = choices
    db.flush()
    res = result(db, atlas, actor.id)
    if sum(c.selected for c in res.candidates) != len(choices):
        fail(422, "部分足迹已变化，请重新选择")
    return res


@router.put("")
def choose(aid: str, data: Selection, request: Request, db: DB, actor: Actor) -> Overlap:
    return replace(db, actor, aid, request, data.choices)


@router.delete("")
def revoke(aid: str, request: Request, db: DB, actor: Actor) -> Overlap:
    return replace(db, actor, aid, request, {})
