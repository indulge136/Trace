from collections import defaultdict

from sqlalchemy import select

from app.core import utc

from . import schemas as dto
from .models import Entry, Interest, Plan, Spot, Stop, Trip


def snapshot(db, aid):
    # Load each collection once. Both directions of a bookmark are derived, never copied.
    spots = list(
        db.scalars(
            select(Spot).filter_by(atlas_id=aid).order_by(Spot.created_at.desc())
        )
    )
    wishes = defaultdict(list)
    for row in db.scalars(select(Interest).join(Spot).where(Spot.atlas_id == aid)):
        wishes[row.place_id].append(row.user_id)
    trips = list(
        db.scalars(
            select(Trip)
            .filter_by(atlas_id=aid)
            .order_by(Trip.start.desc(), Trip.created_at.desc())
        )
    )
    entries = defaultdict(list)
    for e in db.scalars(
        select(Entry)
        .join(Stop)
        .join(Trip)
        .where(Trip.atlas_id == aid)
        .order_by(Entry.created_at)
    ):
        entries[e.stop_id].append(e)
    stops = defaultdict(list)
    visited = {}
    for s in db.scalars(
        select(Stop)
        .join(Trip)
        .where(Trip.atlas_id == aid)
        .order_by(Stop.at, Stop.created_at)
    ):
        stops[s.trip_id].append(
            dto.AtlasStop(**{**vars(s), "at": utc(s.at)}, entries=entries[s.id])
        )
        if s.plan_id:
            visited[s.plan_id] = s.id
    rows = list(
        db.scalars(
            select(Plan)
            .join(Trip)
            .where(Trip.atlas_id == aid, Plan.status != "removed")
            .order_by(Plan.day, Plan.position, Plan.created_at)
        )
    )
    onward = {p.source_id: p.id for p in rows if p.source_id}
    plans = defaultdict(list)
    for p in rows:
        nxt = onward.get(p.id)
        plans[p.trip_id].append(
            dto.AtlasPlan(**vars(p), next_plan_id=nxt, later_stop_id=visited.get(nxt))
        )
    books = []
    for t in trips:
        photos = [photo for s in stops[t.id] for e in s.entries for photo in e.photos]
        cover = (
            t.cover
            if t.cover in photos
            else next(
                (e.pick for s in stops[t.id] for e in s.entries if e.pick),
                next(iter(photos), None),
            )
        )
        books.append(
            dto.AtlasBook(
                **{**vars(t), "cover": cover}, plans=plans[t.id], stops=stops[t.id]
            )
        )
    return dto.AtlasMap(
        places=[dto.AtlasPlace(**vars(p), wishes=wishes[p.id]) for p in spots],
        trips=books,
    )
