import unicodedata
from difflib import SequenceMatcher
from typing import Literal

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import (
    DB,
    Actor,
    Favorite,
    Place,
    Record,
    Subscription,
    User,
    Viewer,
    ancestor_ids,
    check_version,
    descendant_ids,
    fail,
    get_place,
    notify,
    page,
    place_dict,
    public_user,
    receipt,
)

from .models import Correction, DirectoryAction, Question
from .schemas import Aliases, Merge, Message, NewPlace, UpdatePlace

router = APIRouter(tags=["地点目录"])


def norm(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def unique_aliases(name: str, aliases: list[str]) -> list[str]:
    known = {norm(name)}
    clean = []
    for alias in aliases:
        normalized = norm(alias)
        if normalized and normalized not in known:
            known.add(normalized)
            clean.append(alias.strip())
    return clean


def rank_place(p: Place, query: str) -> float | None:
    if not query:
        return 0
    name = norm(p.name)
    if name == query:
        return 0
    words = [name, *map(norm, p.aliases or [])]
    if query in words:
        return 1
    if any(s.startswith(query) for s in words):
        return 2
    if any(query in s for s in words):
        return 3
    if len(query) >= 3:
        similarity = max(SequenceMatcher(None, query, s).ratio() for s in words)
        if similarity >= 0.73:
            return 5 - similarity
    return None


def hierarchy(db: DB, place: Place) -> list[dict]:
    chain = []
    seen = set()
    current = place
    while current and current.status == "active" and current.id not in seen:
        seen.add(current.id)
        chain.append(place_dict(current))
        current = db.get(Place, current.parent_id) if current.parent_id else None
    return chain[::-1]


def detail(db: DB, place: Place) -> dict:
    result = {**place_dict(place), "path": hierarchy(db, place)}
    if place.provider == "amap" and place.scope == "public":
        result["amap_linked"] = True
    return result


def find_places(
    db: DB,
    viewer: User | None,
    q: str,
    parent_id: str | None = None,
    scope: str = "public",
    kind: str | None = None,
    node_id: str | None = None,
):
    stmt = select(Place).where(Place.status == "active")
    if viewer and scope != "public":
        mine = (Place.scope == "private") & (Place.owner_id == viewer.id)
        stmt = stmt.where(mine if scope == "private" else (Place.scope == "public") | mine)
    elif scope == "private":
        return []
    else:
        stmt = stmt.where(Place.scope == "public")
    if parent_id:
        stmt = stmt.where(Place.parent_id == get_place(db, parent_id).id)
    if node_id:
        stmt = stmt.where(Place.id.in_(descendant_ids(db, get_place(db, node_id).id)))
    if kind == "parent":
        stmt = stmt.where(Place.kind.in_(["city", "area"]))
    elif kind:
        stmt = stmt.where(Place.kind == kind)
    needle = norm(q)
    matches = []
    for p in db.scalars(stmt):
        rank = rank_place(p, needle)
        if rank is not None:
            matches.append((rank, p))
    matches.sort(key=lambda item: (item[0], item[1].name, item[1].id))
    return [detail(db, p) for _, p in matches]


def require_admin(actor: User):
    if actor.role != "admin":
        fail(403, "需要管理权限")


def validate_parent(db: DB, kind: str, parent_id: str | None) -> str | None:
    if kind == "city":
        if parent_id:
            fail(422, "城市不能选择上级")
        return None
    if not parent_id:
        return None
    parent = get_place(db, parent_id)
    if parent.kind == "place" or parent.scope != "public":
        fail(422, "请选择公开城市或区域作为上级")
    return parent.id


@router.get("/places")
def list_places(
    db: DB,
    viewer: Viewer,
    q: str = "",
    parent_id: str | None = None,
    scope: Literal["public", "private", "all"] = "all",
    kind: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
):
    return page(find_places(db, viewer, q, parent_id, scope, kind), cursor, limit)


@router.post("/places", status_code=201)
def create_place(body: NewPlace, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, body.model_dump(mode="json"))
    if ticket and ticket.resource_id:
        return detail(db, get_place(db, ticket.resource_id, actor))
    if body.scope == "private" and body.kind != "place":
        fail(422, "私人地点簿只支持具体地点")
    parent = validate_parent(db, body.kind, body.parent_id)
    if bool(body.provider) != bool(body.external_id):
        fail(422, "外部地点来源和编号必须成对提供")
    if body.provider and body.scope != "public":
        fail(422, "私人地点不可绑定公共目录编号")
    existing = select(Place).where(Place.provider == body.provider, Place.external_id == body.external_id)
    if body.provider and (found := db.scalar(existing)):
        if ticket:
            ticket.resource_id = found.id
        return detail(db, get_place(db, found.id))
    if body.provider == "amap":
        from app.modules.maps import verified_place

        if body.kind != "place":
            fail(422, "高德地点必须为具体门店或景点")
        poi = verified_place(body.external_id, body.name)
        body.lat, body.lon = poi["lat"], poi["lon"]
    place = Place(
        name=body.name,
        kind=body.kind,
        parent_id=parent,
        owner_id=actor.id,
        aliases=unique_aliases(body.name, body.aliases),
        scope=body.scope,
        description=body.description,
        lat=body.lat,
        lon=body.lon,
        provider=body.provider or None,
        external_id=body.external_id or None,
    )
    try:
        with db.begin_nested():
            db.add(place)
            db.flush()
    except IntegrityError:
        if body.provider and (found := db.scalar(existing)):
            if ticket:
                ticket.resource_id = found.id
            return detail(db, get_place(db, found.id))
        raise
    if ticket:
        ticket.resource_id = place.id
    return detail(db, place)


@router.get("/places/{place_id}")
def place_detail(place_id: str, db: DB, viewer: Viewer):
    place = get_place(db, place_id, viewer)
    children = db.scalars(
        select(Place)
        .where(Place.parent_id == place.id, Place.status == "active", Place.scope == "public")
        .order_by(Place.name, Place.id)
    )
    return {**detail(db, place), "children": [place_dict(c) for c in children]}


@router.patch("/places/{place_id}")
def update_place(place_id: str, body: UpdatePlace, db: DB, actor: Actor, request: Request):
    place = get_place(db, place_id, actor)
    if place.scope == "public":
        require_admin(actor)
    elif place.owner_id != actor.id:
        fail(404, "地点暂时无法查看")
    check_version(place, request)
    edited = body.model_fields_set
    if "parent_id" in edited and body.parent_id != place.parent_id:
        parent = validate_parent(db, place.kind, body.parent_id)
        if parent and place.id in ancestor_ids(db, parent):
            fail(422, "不能将地点移动到自己的下级")
        place.parent_id = parent
        db.flush()
        check_record_locations(db, place.id)
    original_name = place.name
    original_point = (place.lat, place.lon)
    if body.name is not None:
        place.name = body.name
    if "description" in edited:
        place.description = body.description
    if "aliases" in edited:
        place.aliases = unique_aliases(place.name, body.aliases)
    if edited.intersection({"lat", "lon", "point"}):
        place.lat, place.lon = body.lat, body.lon
    if place.provider == "amap" and (
        place.name != original_name or (place.lat, place.lon) != original_point
    ):
        place.provider = place.external_id = None
    if place.scope == "public":
        db.add(
            DirectoryAction(
                node_id=place.id,
                actor_id=actor.id,
                action="edit",
                details=body.model_dump(exclude_unset=True),
            )
        )
    db.flush()
    return detail(db, place)


@router.delete("/places/{place_id}", status_code=204)
def delete_private_place(place_id: str, db: DB, actor: Actor, request: Request):
    place = get_place(db, place_id, actor)
    if place.scope != "private" or place.owner_id != actor.id:
        fail(403, "公共地点请提交纠错")
    if db.scalar(
        select(Record.id)
        .where(Record.location_id == place.id, Record.kind == "review", Record.status != "deleted")
        .limit(1)
    ):
        fail(409, "这个地点仍有体验记录，请先为它们更换地点或改成日常")
    check_version(place, request)
    from app.modules.capsules import Capsule

    if db.scalar(select(Capsule.id).filter_by(place_id=place.id).limit(1)):
        fail(409, "此处还有时光胶囊，请先在「我的」中处理胶囊")
    place.status = "hidden"
    for record in db.scalars(select(Record).where(Record.location_id == place.id)):
        record.location_id = record.display_location_id = None
        record.version += 1
    return Response(status_code=204)


@router.post("/places/{place_id}/corrections", status_code=201)
def submit_correction(place_id: str, body: Message, db: DB, actor: Actor):
    place = get_place(db, place_id)
    correction = Correction(node_id=place.id, author_id=actor.id, body=body.body)
    db.add(correction)
    db.flush()
    return {"id": correction.id, "status": correction.status}


@router.get("/admin/places/corrections")
def list_corrections(
    db: DB, actor: Actor, status: str = "pending", cursor: str | None = None, limit: int = 20
):
    require_admin(actor)
    rows = db.scalars(
        select(Correction)
        .where(Correction.status == status)
        .order_by(Correction.created_at.desc(), Correction.id)
    )
    return page(
        [
            {
                "id": row.id,
                "place": detail(db, db.get(Place, row.node_id)),
                "body": row.body,
                "author": public_user(db.get(User, row.author_id)),
                "created_at": row.created_at,
                "status": row.status,
                "version": row.version,
            }
            for row in rows
        ],
        cursor,
        limit,
    )


@router.put("/admin/places/corrections/{correction_id}")
def resolve_correction(correction_id: str, db: DB, actor: Actor, request: Request):
    require_admin(actor)
    row = db.get(Correction, correction_id)
    if not row:
        fail(404, "找不到纠错单")
    check_version(row, request)
    row.status = "resolved"
    row.resolved_by = actor.id
    return {"id": row.id, "status": row.status}


@router.put("/admin/places/{place_id}/aliases")
def replace_aliases(place_id: str, body: Aliases, db: DB, actor: Actor, request: Request):
    require_admin(actor)
    return update_place(place_id, UpdatePlace(aliases=body.aliases), db, actor, request)


def check_record_locations(db: DB, root_id: str):
    touched = descendant_ids(db, root_id)
    paths = {}
    for row in db.scalars(
        select(Record).where(Record.location_id.in_(touched), Record.display_location_id.is_not(None))
    ):
        if row.location_id not in paths:
            paths[row.location_id] = ancestor_ids(db, row.location_id)
        if row.display_location_id not in paths[row.location_id]:
            row.display_location_id = None
            row.version += 1
            if row.status == "active":
                notify(
                    db, row.author_id, None, "record", row.id, "地点归属有调整，已隐藏展示位置，可重新选择"
                )


@router.post("/admin/places/merge")
def merge_places(body: Merge, db: DB, actor: Actor):
    from app.modules.mates import MatePost

    require_admin(actor)
    nodes = list(
        db.scalars(
            select(Place)
            .where(
                Place.id.in_([body.source_id, body.target_id]),
                Place.scope == "public",
                Place.status == "active",
            )
            .order_by(Place.id)
            .with_for_update()
        )
    )
    if len(nodes) != 2:
        fail(422, "请指定两个不同的公开地点")
    source = next(p for p in nodes if p.id == body.source_id)
    target = next(p for p in nodes if p.id == body.target_id)
    if source.kind != target.kind or source.id in ancestor_ids(db, target.id):
        fail(422, "只允许合并同级别类型且目标不在原节点下的地点")
    target.aliases = unique_aliases(target.name, [*target.aliases, source.name, *source.aliases])
    target.version += 1
    for model, column in [
        (Place, Place.parent_id),
        (Question, Question.node_id),
        (MatePost, MatePost.node_id),
        (Correction, Correction.node_id),
    ]:
        for item in db.scalars(select(model).where(column == source.id)):
            setattr(item, column.key, target.id)
            item.version += 1
    for record in db.scalars(
        select(Record).where((Record.location_id == source.id) | (Record.display_location_id == source.id))
    ):
        if record.location_id == source.id:
            record.location_id = target.id
        if record.display_location_id == source.id:
            record.display_location_id = target.id
        record.version += 1
    for sub in db.scalars(select(Subscription).where(Subscription.node_id == source.id)):
        if db.scalar(
            select(Subscription).where(Subscription.node_id == target.id, Subscription.user_id == sub.user_id)
        ):
            db.delete(sub)
        else:
            sub.node_id = target.id
    for fav in db.scalars(select(Favorite).filter_by(kind="place", target_id=source.id)):
        if db.scalar(select(Favorite.id).filter_by(kind="place", target_id=target.id, user_id=fav.user_id)):
            db.delete(fav)
        else:
            fav.target_id = target.id
    from app.modules.capsules import Capsule

    for capsule in db.scalars(select(Capsule).filter_by(place_id=source.id)):
        capsule.place_id = target.id
    source.status, source.merged_into = "merged", target.id
    db.add(
        DirectoryAction(
            node_id=target.id,
            actor_id=actor.id,
            action="merge",
            details={"source": source.id, "target": target.id},
        )
    )
    db.flush()
    check_record_locations(db, target.id)
    return detail(db, target)
