from sqlalchemy import func, or_, select, text

from app.core import (
    MediaAsset,
    Place,
    Record,
    User,
    blocked,
    blocked_ids,
    descendant_ids,
    distance_m,
    fail,
    get_place,
    now,
    page,
    place_dict,
    utc,
)

from . import preview
from .models import Claim, Event, Report, Task
from .routing import offset
from .service import ACTIVE, case_of, claim_of, enabled, unsafe


def role_for(t, user):
    if user and user.id == t.requester_id:
        return "owner"
    if user and user.id == t.helper_id:
        return "helper"
    return "visitor"


def accessible(db, t, user):
    if role_for(t, user) != "visitor":
        return True
    return (
        enabled()
        and t.status == "open"
        and utc(t.next_action_at) > now()
        and not unsafe(db, t)
        and not blocked(db, user.id if user else None, t.requester_id)
    )


def view(db, t, user, detail=True, admin=False):
    role = "admin" if admin else role_for(t, user)
    if not admin and not accessible(db, t, user):
        fail(404, "任务不存在或已不可见")
    hidden = not admin and unsafe(db, t)
    actions = []
    if not hidden:
        if t.status == "open" and role == "visitor" and enabled():
            actions.append("claim")
        if role == "owner":
            if t.status == "open":
                actions.append("cancel")
            if t.status in ("submitted", "revision"):
                actions.append("accept")
            if t.status == "submitted" and not t.revision:
                actions.append("request_revision")
            if t.status in ("submitted", "revision", "accepted"):
                actions.append("decision")
            if t.status == "accepted" and t.helper_id:
                if not t.thanked_at:
                    actions.append("thanks")
                elif t.thanks_body:
                    actions.append("withdraw-thanks")
        if role == "helper":
            if t.status == "claimed":
                actions.append("check-in")
            if t.status in ("claimed", "observing"):
                actions.append("release")
            if t.status in ("observing", "revision"):
                actions.append("reports")
        if role in ("owner", "helper") and t.status in ACTIVE:
            actions.append("disputes")
    result = {
        "id": t.id,
        "title": "受限委托" if hidden else t.title,
        "status": t.status,
        "role": role,
        "version": t.version,
        "restricted": hidden,
        "place": {} if hidden else place_dict(db.get(Place, t.place_id)),
        "timezone": t.timezone,
        "server_now": now(),
        "starts_at": utc(t.starts_at),
        "ends_at": utc(t.ends_at),
        "due_at": utc(t.due_at),
        "next_action_at": utc(t.next_action_at) if t.next_action_at else None,
        "reward": {"amount": t.amount, "unit": "demo_point", "status": t.reward_state},
        "questions": [] if hidden else t.questions,
        "allowed_actions": actions,
    }
    if not hidden and role in ("owner", "helper") and t.thanks_body:
        result["thanked_at"] = utc(t.thanked_at)
        if detail:
            result["thanks_body"] = t.thanks_body
    if not hidden and (poi := preview.location(t)):
        # Keep the original place ID for the sample illustration only. Never
        # attribute its reviews or address to the real shop.
        result["place"].update(
            name=poi["name"],
            lat=poi["lat"],
            lon=poi["lon"],
            description=poi["address"],
            sample_poi=poi["id"],
            aliases=[],
        )
    if detail and not hidden and not admin:
        attach_place_photos(db, [result], blocked_ids(db, user))
    if hidden or not detail or role == "visitor":
        return result
    if role == "owner":
        result.update(
            private_rule=t.private_rule,
            max_wait_minutes=t.decision.get("max_wait_minutes"),
            planned_visit_at=utc(t.planned_visit_at) if t.planned_visit_at else None,
            decision={k: v for k, v in t.decision.items() if k != "window_choice"},
        )
    case = case_of(db, t)
    if case:
        result["dispute"] = {
            "reason": case.reason,
            "verdict": case.verdict,
            "explanation": case.explanation,
            "assigned": bool(case.assigned_to),
        }
        if admin:
            if case.assigned_to is None:
                actions.append("assign")
            elif case.assigned_to == user.id and not case.verdict:
                actions.append("resolve")
            if case.assigned_to != user.id:
                result["dispute"]["reason"] = "分派后可查看详情"
                return result
    claim = claim_of(db, t)
    if claim:
        result.update(
            claim_id=claim.id,
            checked_in_at=utc(claim.checked_in_at) if claim.checked_in_at else None,
            proximity=claim.proximity,
        )
    result["revision"] = t.revision
    result["reports"] = []
    for r in db.scalars(
        select(Report).filter_by(task_id=t.id).order_by(Report.edition)
    ):
        if r.submitted_at:
            result["reports"].append(
                {
                    "edition": r.edition,
                    "answers": r.answers,
                    "submitted_at": utc(r.submitted_at),
                }
            )
        elif role == "helper":
            result["draft"] = r.answers
    result["timeline"] = [
        {"action": e.action, "at": utc(e.created_at)}
        for e in db.scalars(
            select(Event).filter_by(task_id=t.id).order_by(Event.created_at)
        )
        if not e.action.startswith("read_")
    ]
    return result


def attach_place_photos(db, items, blocked_authors):
    place_ids = {item["place"]["id"] for item in items if item["place"]}
    if not place_ids:
        return
    # Match only the published location, never the author's precise location.
    photos = (
        select(
            Record.display_location_id.label("place_id"),
            MediaAsset.id.label("photo_id"),
            func.row_number()
            .over(
                partition_by=Record.display_location_id,
                order_by=(Record.occurred_at.desc(), Record.id.desc()),
            )
            .label("rank"),
        )
        .select_from(Record)
        .join(User, User.id == Record.author_id)
        .join(MediaAsset, MediaAsset.target_id == Record.id)
        .where(
            Record.display_location_id.in_(place_ids),
            Record.status == "active",
            Record.visibility == "public",
            # A task pin outlives the feed that supplied it. Only use permanent covers.
            Record.expires_at.is_(None),
            User.status == "active",
            User.id.not_in(blocked_authors),
            MediaAsset.kind == "record",
            MediaAsset.owner_id == Record.author_id,
            MediaAsset.id == Record.media_ids[0].as_string(),
        )
        .subquery()
    )
    covers = dict(
        db.execute(
            select(photos.c.place_id, photos.c.photo_id).where(photos.c.rank == 1)
        ).all()
    )
    for item in items:
        if photo_id := covers.get(item["place"].get("id")):
            item["place_photo_id"] = photo_id


def listing(
    db, user, scope, place_id, q, at, limit, cursor, near=None, *, route=None, path=None
):
    stmt = select(Task).join(Place, Task.place_id == Place.id)
    blocked_authors = blocked_ids(db, user)
    if scope == "open":
        if not enabled():
            return {"items": [], "next_cursor": None}
        stmt = stmt.where(
            Task.status == "open",
            Task.next_action_at > now(),
            Task.requester_id.not_in(blocked_authors),
        )
    else:
        if not user:
            fail(401, "请先登录")
        stmt = stmt.where(
            (Task.requester_id if scope == "posted" else Task.helper_id) == user.id
        )
    if route:
        stmt = stmt.where(Place.lat.is_not(None), Place.lon.is_not(None))
        if user:
            stmt = stmt.where(
                Task.requester_id != user.id,
                ~Task.id.in_(select(Claim.task_id).where(Claim.helper_id == user.id)),
            )
    if place_id:
        selected = get_place(db, place_id)
        match = Task.place_id.in_(descendant_ids(db, selected.id))
        if selected.kind == "place" and preview.locations:
            linked = [
                key
                for key, p in preview.locations.items()
                if selected.provider == "amap" and p["id"] == selected.external_id
            ]
            match = or_(
                match & Task.requester_id.not_in(preview.locations.keys()),
                Task.requester_id.in_(linked),
            )
        stmt = stmt.where(match)
    if q:
        name_match = Place.name.contains(q, autoescape=True)
        if preview.locations:
            matches = [key for key, p in preview.locations.items() if q in p["name"]]
            name_match = or_(
                name_match & Task.requester_id.not_in(preview.locations.keys()),
                Task.requester_id.in_(matches),
            )
        stmt = stmt.where(name_match | Task.title.contains(q, autoescape=True))
    if at:
        stmt = stmt.where(Task.starts_at <= utc(at), Task.ends_at > utc(at))
    if near and db.get_bind().dialect.name == "postgresql":
        nearby = text(
            """ST_DWithin(ST_SetSRID(ST_MakePoint(lon, lat),4326)::geography,
             ST_SetSRID(ST_MakePoint(:x, :y),4326)::geography, :radius)"""
        )
        # PostGIS only knows original sample coordinates. Check live POIs below.
        if preview.locations:
            nearby = or_(nearby, Task.requester_id.in_(preview.locations.keys()))
        stmt = stmt.where(nearby).params(
            x=near.lon, y=near.lat, radius=near.radius * 1.01
        )
    stmt = (
        stmt.order_by(Task.ends_at, Task.created_at, Task.id)
        if scope == "open"
        else stmt.order_by(Task.updated_at.desc(), Task.id)
    )
    items = []
    order = {}
    for t in db.scalars(stmt):
        if scope == "open" and unsafe(db, t):
            continue
        if scope != "open" and (q or place_id) and unsafe(db, t):
            continue
        item = view(db, t, user, False)
        if route:
            p = item["place"]
            distance, progress = offset(path, (p["lat"], p["lon"]))
            if distance > route.radius:
                continue
            item["distance_m"] = round(distance)
            order[t.id] = (progress, distance)
        if near:
            p = item["place"]
            if p.get("lat") is None or p.get("lon") is None:
                continue
            d = distance_m(near.lat, near.lon, p["lat"], p["lon"])
            if d > near.radius:
                continue
            item["distance_m"] = round(d)
        items.append(item)
    if route:
        items.sort(key=lambda row: order[row["id"]])
    if near:
        items.sort(key=lambda row: row["distance_m"])
    search = route or near
    result = page(
        items,
        cursor,
        limit,
        filters=search.model_dump(exclude={"cursor", "limit"}) if search else None,
    )
    attach_place_photos(db, result["items"], blocked_authors)
    return result
