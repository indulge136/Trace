"""Short-lived, aggregate reports about public places, independent of a user's diary."""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field, StrictBool
from sqlalchemy import DateTime, ForeignKey, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from app.core import DB, Actor, Base, Place, User, Viewer, blocked_ids, fail, now, uid, utc

from .discovery import selected_nodes
from .schemas import Discovery, Input, Point

router = APIRouter(tags=["路过提醒"])
Topic = Literal["seat", "queue", "power", "water", "event", "passage"]
LIFETIME = timedelta(minutes=30)


class PlaceSignal(Base):
    __tablename__ = "place_signals"
    place_id: Mapped[str] = mapped_column(ForeignKey("places.id"), primary_key=True)
    topic: Mapped[str] = mapped_column(primary_key=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    state: Mapped[bool]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revision: Mapped[str] = mapped_column(default=uid)
    sample: Mapped[bool] = mapped_column(default=False)


class SignalNearby(Input):
    center: Point
    radius_m: int = Field(ge=1, le=5000)


class SignalAtPlace(Input):
    place_id: str


class SignalReport(Input):
    state: StrictBool | None
    revision: str | None = Field(None, max_length=64)


class SignalSite(BaseModel):
    id: str
    name: str
    lat: float | None
    lon: float | None
    distance_m: int | None


class SignalStatus(BaseModel):
    place: SignalSite
    topic: Topic
    state: bool
    count: int
    observed_at: AwareDatetime
    expires_at: AwareDatetime
    revision: str
    mine: bool | None
    sample: bool


class SignalBoard(BaseModel):
    items: list[SignalStatus]
    nearby: list[SignalSite]


def cleanup_expired(db):
    db.execute(delete(PlaceSignal).where(PlaceSignal.observed_at <= now() - LIFETIME))


def site(place, distance=None):
    return SignalSite(
        id=place.id, name=place.name, lat=place.lat, lon=place.lon,
        distance_m=round(distance) if distance is not None else None,
    )


def public_place(db, place_id, *, write=False):
    place = db.get(Place, place_id, with_for_update=write)
    if not place or place.kind != "place" or place.scope != "public" or place.status != "active":
        fail(404, "请选择一个可用的公共地点")
    return place


def active_reports(db, viewer, instant):
    return (
        select(PlaceSignal)
        .join(User, PlaceSignal.author_id == User.id)
        .where(
            PlaceSignal.observed_at > instant - LIFETIME,
            User.status == "active",
            PlaceSignal.author_id.not_in(blocked_ids(db, viewer)),
        )
        .order_by(PlaceSignal.observed_at.desc(), PlaceSignal.revision.desc())
    )


def summarize(reports, landmark, viewer):
    latest = reports[0]
    count = 0
    # A contradictory observation starts a new run. Earlier confirmations
    # of a free seat, for example, do not apply after the room filled up.
    for item in reports:
        if item.state != latest.state:
            break
        count += 1
    mine = next((r.state for r in reports if viewer and r.author_id == viewer.id), None)
    observed = utc(latest.observed_at)
    return SignalStatus(
        place=landmark, topic=latest.topic, state=latest.state, count=count,
        observed_at=observed, expires_at=observed + LIFETIME, revision=latest.revision,
        mine=mine, sample=any(r.sample for r in reports[:count]),
    )


@router.post("/place-signals/search")
def board(body: SignalNearby | SignalAtPlace, db: DB, viewer: Viewer) -> SignalBoard:
    if isinstance(body, SignalAtPlace):
        sites = [site(public_place(db, body.place_id))]
    else:
        area = Discovery(center=body.center, radius_m=body.radius_m, kind="place")
        sites = [site(p, distance) for p, distance in selected_nodes(db, area)]
        sites.sort(key=lambda p: (p.distance_m, p.id))
    scope = {p.id: p for p in sites}
    if not scope:
        return SignalBoard(items=[], nearby=[])
    query = active_reports(db, viewer, now()).where(PlaceSignal.place_id.in_(list(scope)))
    groups = defaultdict(list)
    for row in db.scalars(query):
        groups[(row.place_id, row.topic)].append(row)
    items = [summarize(rows, scope[pid], viewer) for (pid, _), rows in groups.items()]
    items.sort(key=lambda row: (row.place.distance_m or 0, -row.observed_at.timestamp()))
    return SignalBoard(items=items[:60], nearby=sites[:10])


@router.put("/places/{place_id}/signals/{topic}")
def update(place_id: str, topic: Topic, body: SignalReport, db: DB, actor: Actor) -> SignalStatus | None:
    # Serialize competing reports on one landmark. A confirmation of a card
    # that changed while it was open must never reverse the newer observation.
    place = public_place(db, place_id, write=True)
    instant = now()
    query = active_reports(db, actor, instant).where(
        PlaceSignal.place_id == place_id, PlaceSignal.topic == topic,
    )
    rows = db.scalars(query).all()
    own = db.get(PlaceSignal, (place_id, topic, actor.id))
    if body.state is None:
        if own:
            db.delete(own)
    elif rows and rows[0].state == body.state and rows[0].author_id == actor.id:
        return summarize(rows, site(place), actor)
    else:
        if body.revision and (not rows or (rows[0].revision != body.revision and rows[0].state != body.state)):
            fail(409, "提醒有更新，请看一眼最新情况再确认")
        if not own:
            own = PlaceSignal(place_id=place_id, topic=topic, author_id=actor.id)
            db.add(own)
        own.observed_at = instant
        own.state = body.state
        own.revision = uid()
        own.sample = False
    db.flush()
    current = db.scalars(query).all()
    return summarize(current, site(place), actor) if current else None
