from fastapi import APIRouter, Request
from sqlalchemy import or_, select

from app.core import (
    DB,
    Actor,
    Place,
    Record,
    User,
    ancestor_ids,
    fail,
    get_place,
    is_friend,
    notify,
    receipt,
)
from app.modules.records import Recipient
from app.modules.social.relationships import lock_pair, pair_key

from . import duets, moments, overlap, photos, trips
from . import schemas as dto
from .access import DEMO_ATLAS, access, close_pair, partner_id, update, visible
from .models import Atlas, Interest, Spot
from .views import snapshot

router = APIRouter(tags=["我们的地图册"])
router.include_router(trips.router)
router.include_router(photos.router)
router.include_router(moments.router)
router.include_router(overlap.router)
router.include_router(duets.router)


@router.get("/atlases")
def memberships(db: DB, actor: Actor) -> list[dto.Membership]:
    rows = db.scalars(
        select(Atlas)
        .where(
            or_(Atlas.sender_id == actor.id, Atlas.recipient_id == actor.id),
            Atlas.pair_key.is_not(None),
        )
        .order_by(Atlas.created_at.desc())
    )
    return [
        dto.Membership(
            **vars(a),
            partner=db.get(User, partner_id(a, actor.id)),
            incoming=a.recipient_id == actor.id,
            demo=a.id == DEMO_ATLAS,
        )
        for a in rows
        if visible(db, a, actor)
    ]


@router.post("/atlases/invitations")
def invite(payload: dto.Invite, db: DB, actor: Actor, request: Request):
    from app.samples import DEMO_ID

    other = payload.user_id
    if DEMO_ID in (actor.id, other):
        fail(403, "共享展示账号无法建立私人地图册，请使用独立账号")
    lock_pair(db, actor.id, other)
    if not is_friend(db, actor.id, other):
        fail(404, "请先添加好友")
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    key = pair_key(actor.id, other)
    if db.scalar(select(Atlas.id).filter_by(pair_key=key)):
        fail(409, "双方已有地图册或邀请，请刷新查看")
    a = Atlas(sender_id=actor.id, recipient_id=other, pair_key=key)
    db.add(a)
    db.flush()
    if ticket:
        ticket.resource_id = a.id
    notify(db, other, actor.id, "atlas", a.id, "邀请你共建一本双人地图册")
    return {"id": a.id}


@router.post("/atlases/invitations/{aid}/accept")
def accept(aid: str, db: DB, actor: Actor, request: Request):
    a = access(db, actor, aid, write=True, pending=True)
    if a.recipient_id != actor.id:
        fail(404, "邀请不可用")
    if a.status == "pending":
        update(a, request)
        a.status = "active"
        notify(db, a.sender_id, actor.id, "atlas", a.id, "已接受你的地图册邀请")
    return {"id": a.id}


@router.delete("/atlases/{aid}/membership")
def leave(aid: str, db: DB, actor: Actor, request: Request):
    a = access(db, actor, aid, write=True, pending=True)
    if aid == DEMO_ATLAS:
        fail(403, "共享示例无法解除")
    close_pair(db, a.sender_id, a.recipient_id, request)
    return {"ok": True}


@router.get("/atlases/{aid}/map", response_model_exclude_defaults=True)
def atlas_map(aid: str, db: DB, actor: Actor) -> dto.AtlasMap:
    album = access(db, actor, aid)
    data = snapshot(db, aid)
    data.moments, data.crossings = moments.album_memories(db, album, actor)
    data.duets = duets.shared_pages(db, album, actor)
    return data


def set_wish(db, place_id, user_id, wanted):
    q = select(Interest).filter_by(place_id=place_id, user_id=user_id)
    old = db.scalar(q)
    if wanted and not old:
        db.add(Interest(place_id=place_id, user_id=user_id))
    elif old and not wanted:
        db.delete(old)


def public_spot(db, aid, place):
    spot = db.scalar(select(Spot).filter_by(atlas_id=aid, public_id=place.id))
    if spot:
        return spot
    city = db.scalar(
        select(Place.name).where(
            Place.id.in_(ancestor_ids(db, place.id)), Place.kind == "city"
        )
    )
    spot = Spot(
        atlas_id=aid, public_id=place.id, name=place.name,
        city=city or "", lat=place.lat, lon=place.lon,
    )
    db.add(spot)
    db.flush()
    return spot


@router.post("/atlases/{aid}/places")
def add_place(
    aid: str, payload: dto.AtlasPlaceInput, db: DB, actor: Actor, request: Request
):
    access(db, actor, aid, write=True)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    if payload.public_id is not None:
        p = get_place(db, payload.public_id)
        if p.kind != "place" or p.scope != "public":
            fail(422, "请选择公开的具体地点")
        spot = public_spot(db, aid, p)
    else:
        if not payload.name or (payload.lat is None) != (payload.lon is None):
            fail(422, "请填写地点名，坐标需同时填写")
        data = payload.model_dump()
        spot = db.scalar(select(Spot).filter_by(atlas_id=aid, **data))
        if not spot:
            spot = Spot(atlas_id=aid, **data)
            db.add(spot)
            db.flush()
    set_wish(db, spot.id, actor.id, True)
    if ticket:
        ticket.resource_id = spot.id
    return {"id": spot.id}


@router.put("/atlases/{aid}/places/{pid}/interest")
def wish(aid: str, pid: str, payload: dto.Wish, db: DB, actor: Actor):
    access(db, actor, aid, write=True)
    if not db.scalar(select(Spot.id).filter_by(id=pid, atlas_id=aid)):
        fail(404, "地点不可用")
    set_wish(db, pid, actor.id, payload.wanted)
    return {"id": pid}


def wish_sources(rid, uid):
    # A group share may have several recipients. Only match a reaction in the
    # viewer's own pair, and only the public landmark shown to that recipient.
    return (
        select(Atlas, Place)
        .select_from(Atlas)
        .join(Record, Record.id == rid)
        .join(Recipient, moments.pair_grant(Atlas.sender_id, Atlas.recipient_id))
        .join(Place, Place.id == Record.display_location_id)
        .where(
            or_(Atlas.sender_id == uid, Atlas.recipient_id == uid),
            Atlas.status == "active",
            Atlas.pair_key.is_not(None),
            Record.status == "active",
            Recipient.reaction == "together",
            Place.scope == "public",
            Place.kind == "place",
            Place.status == "active",
        )
    )


def shared_wish(db, album, place, uid):
    other = partner_id(album, uid)
    spot_id = db.scalar(select(Spot.id).filter_by(atlas_id=album.id, public_id=place.id))
    wishes = set(db.scalars(select(Interest.user_id).filter_by(place_id=spot_id))) if spot_id else set()
    return dto.SharedWish(
        atlas_id=album.id, partner=db.get(User, other),
        public_id=place.id, name=place.name, spot_id=spot_id,
        wanted=uid in wishes, partner_wants=other in wishes,
    )


@router.get("/records/{rid}/wishes")
def record_wishes(rid: str, db: DB, actor: Actor) -> list[dto.SharedWish]:
    rows = db.execute(wish_sources(rid, actor.id).order_by(Atlas.created_at.desc()))
    return [
        shared_wish(db, album, place, actor.id)
        for album, place in rows if visible(db, album, actor)
    ]


@router.put("/records/{rid}/wishes/{aid}")
def change_record_wish(
    rid: str, aid: str, payload: dto.PlaceWishInput, db: DB, actor: Actor,
) -> dto.SharedWish:
    album = access(db, actor, aid, write=True)
    # Reacting and editing the audience also lock this row. Recheck the grant
    # and the exact place after locking, before changing either person's map.
    db.scalar(select(Record.id).filter_by(id=rid).with_for_update(read=True))
    source = db.execute(
        wish_sources(rid, actor.id).where(Atlas.id == aid, Place.id == payload.public_id)
    ).first()
    if not source:
        fail(404, "地点或回应已变化，请刷新后重试")
    place = source.Place
    if payload.wanted:
        spot_id = public_spot(db, aid, place).id
    else:
        spot_id = db.scalar(select(Spot.id).filter_by(atlas_id=aid, public_id=place.id))
    if spot_id:
        set_wish(db, spot_id, actor.id, payload.wanted)
        db.flush()
    return shared_wish(db, album, place, actor.id)
