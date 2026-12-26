from fastapi import Request
from sqlalchemy import delete, select

from app.core import Notification, User, blocked, check_version, fail, is_friend, now
from app.modules.social.relationships import pair_key

from .models import Atlas, Duet, Entry, OverlapGrant, Stop, Trip

DEMO_ATLAS = "wuhan-atlas-preview"


def require(obj):
    if obj is None:
        fail(404, "地图册或内容不可用")
    return obj


def partner_id(a, uid):
    if a.sender_id == uid:
        return a.recipient_id
    if a.recipient_id == uid:
        return a.sender_id
    return None


def visible(db, a, user):
    if not a or not user or not a.pair_key or user.status != "active":
        return False
    other = partner_id(a, user.id)
    if not other or not is_friend(db, user.id, other) or blocked(db, user.id, other):
        return False
    return db.get(User, other).status == "active"


def access(db, actor, aid, *, write=False, pending=False):
    q = select(Atlas).filter_by(id=aid)
    # Keep a multi-query snapshot consistent with concurrent edits and revocation.
    a = db.scalar(q.with_for_update(read=not write))
    if not visible(db, a, actor) or (not pending and a.status != "active"):
        fail(404, "地图册不可用")
    return a


def for_trip(db, actor, trip_id, write=True):
    aid = require(db.scalar(select(Trip.atlas_id).filter_by(id=trip_id)))
    access(db, actor, aid, write=write)
    return require(db.get(Trip, trip_id))


def for_item(db, actor, model, key):
    trip = for_trip(
        db, actor, require(db.scalar(select(model.trip_id).filter_by(id=key)))
    )
    return trip, require(db.get(model, key))


def update(obj, request: Request):
    if not request.headers.get("If-Match"):
        fail(428, "缺少内容版本，请刷新重试")
    check_version(obj, request)


def close_pair(db, x, y, request=None):
    a = db.scalar(select(Atlas).filter_by(pair_key=pair_key(x, y)).with_for_update())
    if a:
        a.pair_key = None
        a.status = "ended"
        a.ended_at = now()
        if request is None:
            a.version += 1
        else:
            update(a, request)
        db.execute(delete(OverlapGrant).filter_by(atlas_id=a.id))
        db.execute(delete(Notification).where(
            Notification.kind == "duet", Notification.target_id.in_(select(Duet.id).filter_by(atlas_id=a.id))
        ))
        db.execute(delete(Notification).filter_by(kind="atlas", target_id=a.id))


def entry_query():
    return (
        select(Entry)
        .join(Stop, Stop.id == Entry.stop_id)
        .join(Trip, Trip.id == Stop.trip_id)
        .join(Atlas, Atlas.id == Trip.atlas_id)
    )


def media_allowed(db, asset, viewer):
    if not viewer:
        return False
    row = db.execute(
        entry_query()
        .add_columns(Atlas)
        .where(
            Entry.id == asset.target_id,
            Entry.author_id == asset.owner_id,
            Atlas.status == "active",
        )
    ).first()
    return bool(row and asset.id in row[0].photos and visible(db, row[1], viewer))
