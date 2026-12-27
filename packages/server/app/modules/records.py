"""Personal records, recipient projections, calendar views and independent drafts."""

from datetime import UTC, datetime, time, timedelta
from datetime import date as day_type
from itertools import batched
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import JSON, ForeignKey, UniqueConstraint, delete, func, or_, select
from sqlalchemy.orm import Mapped, mapped_column, undefer

from app.core import (
    DB,
    Actor,
    Base,
    Entity,
    MediaAsset,
    Notification,
    Place,
    Record,
    User,
    Viewer,
    ancestor_ids,
    blocked,
    blocked_ids,
    check_version,
    descendant_ids,
    distance_m,
    fail,
    get_place,
    is_friend,
    notify,
    now,
    page,
    place_dict,
    public_user,
    receipt,
    utc,
)
from app.media import bind_media
from app.modules.mates import Topic, canonical_topics, resolve_topics
from app.modules.record_engagement import (
    VOICE_RATE,
    RecordComment,
    VoicePCM,
    decode_voice,
    detach_comment_media,
    engagement_map,
    revoke_engagement,
    wav_response,
)
from app.modules.social.relationships import friend_list

router = APIRouter(tags=["足迹与好友"])


class Recipient(Entity, Base):
    __tablename__ = "record_recipients"
    __table_args__ = (UniqueConstraint("record_id", "user_id"),)
    record_id: Mapped[str] = mapped_column(ForeignKey("records.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    reaction: Mapped[str | None]


class Draft(Entity, Base):
    __tablename__ = "record_drafts"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    source_record_id: Mapped[str | None] = mapped_column(ForeignKey("records.id"))
    base_version: Mapped[int | None]
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    media_ids: Mapped[list] = mapped_column(JSON, default=list)


class Experience(BaseModel):
    cost_minor: int | None = Field(None, ge=0, le=10**10)
    currency: str = Field("CNY", pattern="^[A-Z]{3}$")
    wait_min: int | None = Field(None, ge=0, le=10080)
    highlights: str = Field("", max_length=500)
    tips: str = Field("", max_length=500)


class Audience(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visibility: Literal["private", "selected", "public"] = "private"
    share_duration: Literal["30m", "2h", "tonight", "24h"] | None = None
    display_location_id: str | None = None
    recipient_ids: list[str] = Field(default_factory=list, max_length=500)


class Input(Audience):
    kind: Literal["note", "review"] = "note"
    location_id: str | None = None
    body: str = Field("", max_length=3000)
    voice_pcm: VoicePCM | None = None
    media_ids: list[str] = Field(default_factory=list, max_length=9)
    timezone: str = "Asia/Shanghai"
    occurred_at: AwareDatetime = Field(default_factory=now)
    topics: list[dict[str, str] | str] = Field(default_factory=list, max_length=20)
    experience: Experience = Field(default_factory=Experience)


class DraftInput(BaseModel):
    source_record_id: str | None = None
    base_version: int | None = None
    payload: dict
    media_ids: list[str] = Field(default_factory=list, max_length=9)


class Reaction(BaseModel):
    kind: Literal["seen", "like", "laugh", "pat", "sticker", "together"]


class StopInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    arrived_at: AwareDatetime
    departed_at: AwareDatetime
    duration_minutes: int | None = Field(None, ge=0)
    media_ids: list[str] = Field(default_factory=list, max_length=9)
    timezone: str
    body: str = Field("", max_length=3000)
    location_id: str | None = None


class RoutePoint(BaseModel):
    id: str
    place_id: str
    name: str
    lat: float
    lon: float
    occurred_at: AwareDatetime
    media_id: str | None
    body: str = Field(max_length=120)
    reactions: list[str] = Field(default_factory=list)
    expires_at: AwareDatetime | None = None


class RouteMap(BaseModel):
    total: int
    points: list[RoutePoint]
    segments: list[list[str]]


def audience(db, r):
    return {x.user_id: x for x in db.scalars(select(Recipient).filter_by(record_id=r.id))}


def can_read(db, r, viewer, public=False, *, hidden=None, recipients=None, friends=None):
    if not r or r.status != "active" or db.get(User, r.author_id).status != "active":
        return False
    if viewer and (r.author_id in hidden if hidden is not None else blocked(db, viewer.id, r.author_id)):
        return False
    if not r.share_active:
        return bool(not public and viewer and viewer.id == r.author_id)
    if r.visibility == "public":
        return True
    if public or not viewer:
        return False
    if viewer.id == r.author_id:
        return True
    if r.visibility != "selected":
        return False
    if recipients is None:
        recipients = audience(db, r)
    return viewer.id in recipients and (
        r.author_id in friends if friends is not None else is_friend(db, viewer.id, r.author_id)
    )


def visible_location(place, owner_id=None):
    if not place or place.status != "active":
        return None
    if place.scope == "public" or (owner_id and place.owner_id == owner_id):
        return place_dict(place)
    return None


def publication_time(record):
    # Public surfaces show coarse publication time, never the precise time of a visit.
    published = utc(record.shared_at or record.created_at)
    return published.replace(minute=published.minute // 10 * 10, second=0, microsecond=0)


def record_dict(db, r, viewer, public=False, *, engagement=None, hidden=None, recipients=None, friends=None):
    if not can_read(db, r, viewer, public, hidden=hidden, recipients=recipients, friends=friends):
        return None
    mine = not public and viewer and viewer.id == r.author_id
    expired = not r.share_active
    if expired and not mine:
        return None
    visibility = "private" if expired else r.visibility
    full_time = mine or visibility == "selected"
    local = utc(r.occurred_at).astimezone(ZoneInfo(r.timezone))
    location_id = r.location_id if mine else r.display_location_id
    place = db.get(Place, location_id) if location_id else None
    location = visible_location(place, r.author_id if mine else None)
    if location and not mine and place.kind != "place":
        location = {k: location[k] for k in ("id", "name", "kind", "scope")}
    data = dict(
        id=r.id,
        author=public_user(db.get(User, r.author_id)),
        kind=r.kind,
        body=r.body,
        voice_ms=r.voice_ms,
        place=location,
        media_ids=r.media_ids,
        topics=canonical_topics(db, r.topics) if r.visibility == "public" else r.topics,
        experience=r.experience,
        occurred_at=local.isoformat() if full_time else local.date().isoformat(),
        created_at=utc(r.created_at).isoformat() if mine else utc(r.created_at).date().isoformat(),
        published_at=publication_time(r).isoformat() if visibility != "private" else None,
        visibility=visibility,
        share_duration=r.share_duration if not expired else None,
        expires_at=utc(r.expires_at).isoformat() if r.expires_at else None,
        expired=expired,
        display_location_id=r.display_location_id if mine else (location["id"] if location else None),
        version=r.version + int(expired),
    )
    data.update(engagement if engagement is not None else engagement_map(db, [r.id], viewer)[r.id])
    if expired:
        recipients = {}
        data["display_location_id"] = None
    elif recipients is None and (mine or visibility == "selected"):
        recipients = audience(db, r)
    if mine:
        data.update(
            location_id=r.location_id,
            duration_minutes=r.duration_minutes,
            timezone=r.timezone,
            recipient_ids=list(recipients),
            recipients=[
                dict(**public_user(db.get(User, id)), reaction=x.reaction) for id, x in recipients.items()
            ],
        )
    elif visibility == "selected":
        data.update(my_reaction=recipients[viewer.id].reaction, timezone=r.timezone)
    return data


def public_cards(db, rows, viewer):
    return _record_cards(db, rows, viewer, "public")


def _record_cards(db, rows, viewer, scope):
    """Share data across a single list request, keeping the detail view's access checks."""
    hidden = blocked_ids(db, viewer)
    rows = [
        r
        for r in rows
        if r.status == "active"
        and r.author_id not in hidden
        and (scope != "public" or r.current_visibility == "public")
    ]
    if not rows:
        return
    ids = [r.id for r in rows]
    recipients = {}
    if scope != "public":
        stmt = select(Recipient).where(Recipient.record_id.in_(ids))
        if scope == "inbox":
            stmt = stmt.where(Recipient.user_id == viewer.id)
        for recipient in db.scalars(stmt):
            recipients.setdefault(recipient.record_id, {})[recipient.user_id] = recipient

    # Keep references until projection finishes; SQLAlchemy's identity map uses weak references.
    friends = None
    if scope == "inbox":
        users = friend_list(db, viewer.id)
        friends = {user.id for user in users}
    else:
        user_ids = {r.author_id for r in rows} | {uid for group in recipients.values() for uid in group}
        users = db.scalars(select(User).where(User.id.in_(user_ids))).all()
    locations = {r.location_id if scope == "mine" else r.display_location_id for r in rows} - {None}
    _places = db.scalars(select(Place).where(Place.id.in_(locations))).all() if locations else []
    topics = {item["id"] for r in rows if r.visibility == "public" for item in r.topics if item.get("id")}
    _topics = db.scalars(select(Topic).where(Topic.id.in_(topics))).all() if topics else []
    from app.modules.relays import badges

    stats = engagement_map(db, ids, viewer, hidden=hidden)
    relays = badges(db, viewer, rows, hidden) if scope != "inbox" else {}
    for row in rows:
        card = record_dict(
            db,
            row,
            viewer,
            public=scope == "public",
            engagement=stats[row.id],
            hidden=hidden,
            recipients=recipients.get(row.id, {}),
            friends=friends,
        )
        if card:
            if row.id in relays:
                card["relay"] = relays[row.id]
            yield row, card


def remove_access(db, r, recipient):
    revoke_engagement(db, r.id, recipient.user_id)
    db.execute(
        delete(Notification).where(
            Notification.kind.in_(["record", "reaction"]),
            Notification.target_id == r.id,
            (Notification.recipient_id == recipient.user_id) | (Notification.actor_id == recipient.user_id),
        )
    )
    db.delete(recipient)


def revoke_pair(db, a_id, b_id):
    rows = db.execute(
        select(Record, Recipient)
        .join(Recipient, Recipient.record_id == Record.id)
        .where(Record.author_id.in_([a_id, b_id]), Recipient.user_id.in_([a_id, b_id]))
        .with_for_update()
    ).all()
    for r, item in rows:
        remove_access(db, r, item)
        if not audience(db, r):
            r.visibility = "private"
            r.display_location_id = None
            r.expires_at = r.share_duration = r.shared_at = None
        r.version += 1


def owned(db, id, actor):
    r = db.get(Record, id, with_for_update=True)
    if not r or r.author_id != actor.id or r.status != "active":
        fail(404, "记录不可用")
    return r


def settle_expiry(db, r):
    """Commit the implicit audience change under the edit lock before checking the client's version."""
    if r.share_active:
        return
    from app.modules.relays import detach

    detach(db, r.id)
    for recipient in audience(db, r).values():
        remove_access(db, r, recipient)
    r.visibility = "private"
    r.display_location_id = None
    r.expires_at = r.share_duration = r.shared_at = None
    r.version += 1
    db.flush()


def parse_input(values):
    try:
        return Input.model_validate(values)
    except ValidationError as exc:
        fail(422, "请检查记录内容、时间和可见范围：" + str(exc.errors()[0]["loc"][0]))


def topic_items(db, items, public):
    items = [{"name": t} if isinstance(t, str) else t for t in items]
    if public:
        return resolve_topics(db, items)
    names = [x.get("name", "").strip()[:60] for x in items]
    return [{"name": v} for v in dict.fromkeys(names) if v]


def update_sharing(r, inp, zone):
    if inp.visibility == "private":
        r.expires_at = r.share_duration = r.shared_at = None
    elif inp.visibility != r.visibility or inp.share_duration != r.share_duration:
        instant = now()
        if inp.visibility != r.visibility:
            r.shared_at = instant
        duration = inp.share_duration
        r.share_duration = duration
        if duration == "tonight":
            tomorrow = instant.astimezone(zone).date() + timedelta(days=1)
            r.expires_at = datetime.combine(tomorrow, time.min, zone).astimezone(UTC)
        elif duration:
            r.expires_at = instant + timedelta(minutes={"30m": 30, "2h": 120, "24h": 1440}[duration])
        else:
            r.expires_at = None
    r.visibility = inp.visibility


def write(db, actor, inp: Input, r=None, *, draft_id=None):
    # Omission keeps a previous clip when a caller only edits text or changes the audience.
    change_voice = "voice_pcm" in inp.model_fields_set
    voice = decode_voice(inp.voice_pcm) if inp.voice_pcm is not None else None
    has_voice = bool(voice) if change_voice else bool(r and r.voice_ms)
    if not inp.body.strip() and not inp.media_ids and not has_voice:
        if inp.kind == "review" or not inp.location_id:
            fail(422, "写点文字、选一张照片，或为足迹添加地点")
        if inp.visibility != "private" and not inp.display_location_id:
            fail(422, "仅记录地点时，请选择要分享的位置")
    if inp.occurred_at > now():
        fail(422, "记录时间不能晚于现在")
    try:
        zone = ZoneInfo(inp.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        fail(422, "请选择正确的时区")
    if inp.kind == "review" and not inp.location_id:
        fail(422, "请为探店体验选择地点或区域")
    if inp.location_id:
        inp.location_id = get_place(db, inp.location_id, actor).id
    if inp.visibility == "private":
        inp.display_location_id = None
    if inp.display_location_id:
        shown = get_place(db, inp.display_location_id)
        if shown.id not in ancestor_ids(db, inp.location_id):
            fail(422, "展示位置需为所选地点或其上级区域")
        inp.display_location_id = shown.id
    requested = set(inp.recipient_ids)
    if (inp.visibility == "selected") != bool(requested):
        fail(422, "请确认分享对象和可见范围")
    if requested:
        db.scalars(
            select(User).where(User.id.in_(requested | {actor.id})).order_by(User.id).with_for_update()
        ).all()
        if any(not is_friend(db, actor.id, k) or blocked(db, actor.id, k) for k in requested):
            fail(422, "部分好友关系已失效，请重新选择")
    creating = r is None
    if not creating and r.visibility == "public" and (
        inp.visibility != "public" or inp.kind != "note" or inp.display_location_id != r.display_location_id
        or inp.media_ids[:1] != r.media_ids[:1]
    ):
        from app.modules.relays import detach

        detach(db, r.id)
    if creating:
        r = Record(author_id=actor.id)
        db.add(r)
    elif r.location_id != inp.location_id or utc(r.occurred_at) != inp.occurred_at:
        r.duration_minutes = None
    r.body = inp.body.strip()
    if change_voice:
        r.voice = voice
        r.voice_ms = len(voice) * 1000 // (2 * VOICE_RATE) if voice else None
    r.kind = inp.kind
    r.occurred_at = utc(inp.occurred_at)
    r.timezone = inp.timezone
    r.location_id = inp.location_id
    r.display_location_id = inp.display_location_id
    r.media_ids = inp.media_ids
    update_sharing(r, inp, zone)
    r.experience = inp.experience.model_dump(exclude_none=True) if r.kind == "review" else {}
    r.topics = topic_items(db, inp.topics, r.visibility == "public")
    db.flush()
    if creating and r.location_id:
        from app.modules.capsules import record_return

        record_return(db, r)
    bind_media(db, actor, r.media_ids, "record", r.id, draft_id=draft_id)
    old = audience(db, r)
    for key in old.keys() - requested:
        remove_access(db, r, old[key])
    for key in requested - old.keys():
        db.add(Recipient(record_id=r.id, user_id=key))
        notify(db, key, actor.id, "record", r.id, "分享了一条足迹")
    db.flush()
    return r


def edit_input(db, r, patch):
    values = {k: getattr(r, k) for k in Input.model_fields if k not in ("recipient_ids", "voice_pcm")}
    values["occurred_at"] = utc(r.occurred_at)
    values["recipient_ids"] = list(audience(db, r))
    if "location_id" in patch and patch["location_id"] != r.location_id:
        values["display_location_id"] = None
    if patch.get("visibility") in ("public", "private"):
        values["recipient_ids"] = []
    return parse_input({**values, **patch})


@router.post("/records", status_code=201)
def create(inp: Input, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, inp.model_dump(mode="json", exclude_unset=True))
    if ticket and ticket.resource_id:
        return record_dict(db, owned(db, ticket.resource_id, actor), actor)
    r = write(db, actor, inp)
    if ticket:
        ticket.resource_id = r.id
    return record_dict(db, r, actor)


def shared_with(stmt, viewer_id):
    return stmt.join(Recipient, Recipient.record_id == Record.id).where(
        Recipient.user_id == viewer_id, Record.visibility == "selected", Record.share_active
    )


def local_date_window(stmt, since: day_type, until: day_type):
    # Narrow the indexed UTC range first. Each record's local date is checked after conversion.
    if since > day_type.min:
        stmt = stmt.where(Record.occurred_at >= datetime.combine(since - timedelta(days=1), time.min, UTC))
    if until < day_type.max:
        stmt = stmt.where(Record.occurred_at <= datetime.combine(until + timedelta(days=1), time.max, UTC))
    return stmt


def query_rows(
    db,
    viewer,
    scope,
    author_id=None,
    date=None,
    node_id=None,
    q="",
    visibility=None,
    topic_ids=None,
    day=False,
    recent=False,
    kind=None,
):
    stmt = select(Record).filter_by(status="active")
    if scope in ("mine", "inbox") and not viewer:
        fail(401, "请先登录")
    if scope == "mine":
        stmt = stmt.where(Record.author_id == viewer.id)
    elif scope == "inbox":
        stmt = shared_with(stmt, viewer.id)
    else:
        stmt = stmt.where(Record.visibility == "public", Record.share_active)
    if kind:
        stmt = stmt.where(Record.kind == kind)
    if author_id:
        stmt = stmt.where(Record.author_id == author_id)
    if date:
        stmt = local_date_window(stmt, date, date)
    if node_id:
        column = Record.location_id if scope == "mine" else Record.display_location_id
        stmt = stmt.where(column.in_(descendant_ids(db, node_id)))
    if visibility and scope == "mine":
        if visibility == "private":
            stmt = stmt.where(or_(Record.visibility == "private", ~Record.share_active))
        else:
            stmt = stmt.where(Record.visibility == visibility, Record.share_active)
    order_time = Record.occurred_at
    if recent and scope == "public":
        order_time = func.coalesce(Record.shared_at, Record.created_at)
        stmt = stmt.where(order_time >= now() - timedelta(hours=24))
    results = []
    rows = db.scalars(stmt.order_by(order_time.desc(), Record.id))
    for r, item in _record_cards(db, rows, viewer, scope):
        if date:
            tz = r.timezone if day or scope != "inbox" else viewer.timezone
            if utc(r.occurred_at).astimezone(ZoneInfo(tz)).date() != date:
                continue
        if topic_ids and not any(t.get("id") in topic_ids for t in item["topics"]):
            continue
        fields = [r.body, (item["place"] or {}).get("name", ""), *(t["name"] for t in item["topics"])]
        if "relay" in item:
            fields.append(item["relay"]["prompt"])
        if q and not any(q.casefold() in field.casefold() for field in fields):
            continue
        results.append(item)
    return results


@router.get("/records")
def records(
    db: DB,
    viewer: Viewer,
    scope: Literal["mine", "inbox", "public"] = "public",
    author_id: str | None = None,
    date: day_type | None = None,
    node_id: str | None = None,
    q: str = "",
    visibility: str | None = None,
    topic_ids: str = "",
    recent: bool = False,
    kind: Literal["note", "review"] | None = None,
    limit: int = 20,
    cursor: str | None = None,
):
    rows = query_rows(
        db,
        viewer,
        scope,
        author_id,
        date,
        node_id,
        q,
        visibility,
        topic_ids.split(",") if topic_ids else None,
        recent=recent,
        kind=kind,
    )
    return page(rows, cursor, limit)


def route_caption(body: str, voice_ms: int | None) -> str:
    if voice_ms and not body:
        return f"语音足迹 · {(voice_ms + 999) // 1000} 秒"
    return body[:120]


def route_point(record_id, occurred_at, place, media_ids, body, voice_ms):
    if not place or place["kind"] != "place" or place.get("lat") is None or place.get("lon") is None:
        return None
    return RoutePoint(
        id=record_id,
        place_id=place["id"],
        name=place["name"],
        lat=place["lat"],
        lon=place["lon"],
        occurred_at=occurred_at,
        media_id=media_ids[0] if media_ids else None,
        body=route_caption(body, voice_ms),
    )


def route_segments(db, points: list[RoutePoint]) -> list[list[str]]:
    if not points:
        return []
    # Resolve all nested districts in a single walk, using UNION to stop at repeated ancestors.
    locations = {point.place_id for point in points}
    tree = (
        select(Place.id.label("origin"), Place.id, Place.parent_id, Place.kind)
        .where(Place.id.in_(locations))
        .cte("route_tree", recursive=True)
    )
    tree = tree.union(
        select(tree.c.origin, Place.id, Place.parent_id, Place.kind).join(Place, Place.id == tree.c.parent_id)
    )
    cities = dict(db.execute(select(tree.c.origin, tree.c.id).where(tree.c.kind == "city")).all())

    segments = []
    previous = None
    city = None
    for point in points:
        current = cities.get(point.place_id)
        # An independent/private stop can join nearby points without bridging two known cities.
        if (
            previous is None
            or point.occurred_at.date() != previous.occurred_at.date()
            or (city and current and city != current)
            or distance_m(previous.lat, previous.lon, point.lat, point.lon) > 50_000
        ):
            segments.append([])
            city = None
        segments[-1].append(point.id)
        city = current or city
        previous = point
    return segments


def attach_reactions(db, points, recipient_id):
    # A friend's map may show only my reactions. Their other recipients remain private.
    for group in batched(points, 500):
        by_id = {point.id: point for point in group}
        stmt = (
            select(Recipient.record_id, Recipient.reaction)
            .join(Record, Record.id == Recipient.record_id)
            .where(
                Recipient.record_id.in_(by_id.keys()),
                Recipient.reaction.is_not(None),
                Record.share_active,
                Record.visibility == "selected",
            )
        )
        if recipient_id:
            stmt = stmt.where(Recipient.user_id == recipient_id)
        responses = {}
        for record_id, reaction in db.execute(stmt.order_by(Recipient.updated_at.desc(), Recipient.id)):
            responses.setdefault(record_id, []).append(reaction)
        for record_id, reactions in responses.items():
            by_id[record_id].reactions = reactions


@router.get("/records/routes", response_model_exclude_unset=True)
def routes(
    db: DB,
    actor: Actor,
    since: day_type,
    until: day_type,
    author_id: str | None = None,
    latest: bool = False,
) -> RouteMap:
    """Map my stops or the precise stops a friend shared with me. Latest selects the last mapped local day."""
    if since > until:
        fail(422, "开始日期不能晚于结束日期")
    if author_id is None:
        author_id = actor.id
    mine = author_id == actor.id
    if not mine:
        author = db.get(User, author_id)
        if (
            not author
            or author.status != "active"
            or not is_friend(db, actor.id, author_id)
            or blocked(db, actor.id, author_id)
        ):
            fail(404, "暂时无法查看这位好友的足迹")
    location_id = Record.location_id if mine else Record.display_location_id
    stmt = (
        select(
            Record.id, Record.occurred_at, Record.timezone, Record.media_ids,
            Record.body, Record.voice_ms, Record.expires_at, Place,
        )
        .outerjoin(Place, location_id == Place.id)
        .where(Record.author_id == author_id, Record.status == "active")
        .order_by(Record.occurred_at.desc(), Record.id)
    )
    if not mine:
        stmt = shared_with(stmt, actor.id)
    stmt = local_date_window(stmt, since, until)
    total = 0
    points = []
    latest_day = None
    with db.execute(stmt.execution_options(yield_per=128)) as rows:
        for record_id, occurred, timezone, media_ids, body, voice_ms, expires_at, place in rows:
            instant = utc(occurred)
            # A local date can be one day ahead of UTC. Older rows cannot belong to the latest day.
            if latest_day and (latest_day - instant.date()).days > 1:
                break
            local = instant.astimezone(ZoneInfo(timezone))
            day = local.date()
            if not since <= day <= until or (latest_day and day < latest_day):
                continue
            total += 1
            location = visible_location(place, actor.id if mine else None)
            point = route_point(record_id, local, location, media_ids, body, voice_ms)
            if not point:
                continue
            if expires_at and utc(expires_at) > now():
                point.expires_at = utc(expires_at)
            if latest and day != latest_day:
                latest_day = day
                points.clear()
            points.append(point)
    points.reverse()
    attach_reactions(db, points, None if mine else actor.id)
    if latest or not mine:
        total = len(points)
    return RouteMap(total=total, points=points, segments=route_segments(db, points))


@router.get("/records/day")
def daily(
    db: DB,
    actor: Actor,
    date: day_type,
    scope: Literal["mine", "inbox"] = "mine",
    author_id: str | None = None,
):
    if scope == "inbox" and not author_id:
        fail(422, "请选择要看的好友")
    rows = list(reversed(query_rows(db, actor, scope, author_id, date, day=True)))
    points = []
    for item in rows:
        point = route_point(
            item["id"], item["occurred_at"], item["place"], item["media_ids"], item["body"], item["voice_ms"]
        )
        if point:
            points.append(point)
    return {"items": rows, "segments": route_segments(db, points)}


@router.post("/records/stops", status_code=201)
def save_stop(inp: StopInput, db: DB, actor: Actor, request: Request):
    """Create a confirmed private stop and its optional address in one transaction."""
    payload = inp.model_dump(mode="json", exclude={"media_ids", "duration_minutes"})
    if inp.media_ids:
        payload["media_ids"] = inp.media_ids
    if inp.duration_minutes is not None:
        payload["duration_minutes"] = inp.duration_minutes
    ticket = receipt(db, actor, request, payload)
    if ticket and ticket.resource_id:
        return record_dict(db, owned(db, ticket.resource_id, actor), actor)
    if inp.departed_at < inp.arrived_at or inp.departed_at > now():
        fail(422, "请确认停留时间")
    location_id = inp.location_id
    if not location_id:
        place = Place(
            name=inp.name, kind="place", scope="private", owner_id=actor.id, lat=inp.lat, lon=inp.lon
        )
        db.add(place)
        db.flush()
        location_id = place.id
    elapsed = (inp.departed_at - inp.arrived_at) // timedelta(minutes=1)
    duration = inp.duration_minutes if inp.duration_minutes is not None else elapsed
    if duration > elapsed:
        fail(422, "停留时长不能超过到离时间范围")
    record = write(
        db,
        actor,
        Input(
            location_id=location_id,
            timezone=inp.timezone,
            occurred_at=inp.arrived_at,
            body=inp.body or (f"在{inp.name}停留了 {duration} 分钟" if duration else ""),
            media_ids=inp.media_ids,
        ),
    )
    record.duration_minutes = duration or None
    if ticket:
        ticket.resource_id = record.id
    return record_dict(db, record, actor)


@router.get("/records/{id}")
def detail(id: str, db: DB, viewer: Viewer):
    from app.modules.relays import badges

    row = db.get(Record, id)
    item = record_dict(db, row, viewer)
    if not item:
        fail(404, "这条记录暂时无法查看")
    if item["visibility"] == "public" and (relay := badges(db, viewer, [row]).get(id)):
        item["relay"] = relay
    return item


@router.get("/records/{id}/voice", response_class=Response)
def record_voice(id: str, db: DB, viewer: Viewer):
    item = db.get(Record, id, options=[undefer(Record.voice)])
    if not can_read(db, item, viewer) or not item.voice:
        fail(404, "语音已不可用")
    return wav_response(item.voice)


@router.patch("/records/{id}")
def edit(id: str, inp: dict, request: Request, db: DB, actor: Actor):
    r = owned(db, id, actor)
    settle_expiry(db, r)
    check_version(r, request)
    return record_dict(db, write(db, actor, edit_input(db, r, inp), r), actor)


@router.put("/records/{id}/audience")
def set_audience(id: str, inp: Audience, request: Request, db: DB, actor: Actor):
    return edit(id, inp.model_dump(exclude_unset=True), request, db, actor)


@router.delete("/records/{id}", status_code=204)
def remove(id: str, db: DB, actor: Actor):
    from app.modules.relays import detach

    r = owned(db, id, actor)
    detach(db, id)
    for item in audience(db, r).values():
        remove_access(db, r, item)
    r.status = "deleted"
    r.voice = r.voice_ms = None
    detach_comment_media(db, select(RecordComment.id).where(RecordComment.record_id == id))
    bind_media(db, actor, [], "record", r.id)
    return Response(status_code=204)


def react(db, actor, id, kind):
    r = db.get(Record, id, with_for_update=True)
    if not can_read(db, r, actor) or actor.id not in (members := audience(db, r)):
        fail(404, "无法回应这条记录")
    existing = members[actor.id]
    if existing.reaction != kind:
        db.execute(delete(Notification).filter_by(kind="reaction", target_id=id, actor_id=actor.id))
        existing.reaction = kind
        if kind:
            notify(db, r.author_id, actor.id, "reaction", id, "回应了你的足迹")
    return {"kind": kind}


@router.put("/records/{id}/reaction")
def give_reaction(id: str, inp: Reaction, db: DB, actor: Actor):
    return react(db, actor, id, inp.kind)


@router.delete("/records/{id}/reaction")
def cancel_reaction(id: str, db: DB, actor: Actor):
    return react(db, actor, id, None)


def draft_row(db, id, actor):
    draft = db.get(Draft, id, with_for_update=True)
    if not draft or draft.owner_id != actor.id:
        fail(404, "草稿不存在")
    return draft


def draft_view(d):
    payload = dict(d.payload)
    # Explicit null tells the editor an earlier clip has been removed from the source.
    has_voice = payload.get("voice_pcm") is not None
    if has_voice:
        payload.pop("voice_pcm")
    return dict(
        id=d.id, version=d.version, owner_id=d.owner_id, source_record_id=d.source_record_id,
        base_version=d.base_version, created_at=d.created_at, updated_at=d.updated_at,
        media_ids=d.media_ids, has_voice=has_voice, payload=payload,
    )


def save_draft(db, actor, inp, d):
    if inp.payload.get("voice_pcm") is not None:
        decode_voice(inp.payload["voice_pcm"])
    elif (
        "voice_pcm" not in inp.payload and d.payload and "voice_pcm" in d.payload
        and inp.source_record_id == d.source_record_id
    ):
        inp.payload["voice_pcm"] = d.payload["voice_pcm"]
    if inp.source_record_id:
        src = owned(db, inp.source_record_id, actor)
        if inp.base_version is None:
            fail(422, "需要草稿基准版本")
    else:
        src = None
    d.source_record_id = inp.source_record_id
    d.base_version = inp.base_version
    d.payload = inp.payload
    d.media_ids = inp.media_ids
    db.flush()
    fresh = [k for k in d.media_ids if not src or k not in src.media_ids]
    for key in fresh:
        asset = db.get(MediaAsset, key)
        if not asset or (asset.kind == "draft" and asset.target_id != d.id):
            fail(422, "草稿附件不可用")
    bind_media(db, actor, fresh, "draft", d.id)
    return d


@router.post("/record-drafts", status_code=201)
def new_draft(inp: DraftInput, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, inp.model_dump())
    if ticket and ticket.resource_id:
        return draft_view(draft_row(db, ticket.resource_id, actor))
    d = Draft(owner_id=actor.id)
    db.add(d)
    d = save_draft(db, actor, inp, d)
    if ticket:
        ticket.resource_id = d.id
    return draft_view(d)


@router.get("/record-drafts")
def drafts(db: DB, actor: Actor, cursor: str | None = None, limit: int = 20):
    result = page(
        list(db.scalars(select(Draft).filter_by(owner_id=actor.id).order_by(Draft.updated_at.desc()))),
        cursor,
        limit,
    )
    result["items"] = [draft_view(d) for d in result["items"]]
    return result


@router.get("/record-drafts/{id}")
def read_draft(id: str, db: DB, actor: Actor):
    return draft_view(draft_row(db, id, actor))


@router.get("/record-drafts/{id}/voice", response_class=Response)
def draft_voice(id: str, db: DB, actor: Actor):
    data = draft_row(db, id, actor).payload.get("voice_pcm")
    if not data:
        fail(404, "语音已不可用")
    return wav_response(decode_voice(data))


@router.patch("/record-drafts/{id}")
def modify_draft(id: str, inp: DraftInput, request: Request, db: DB, actor: Actor):
    d = draft_row(db, id, actor)
    check_version(d, request)
    return draft_view(save_draft(db, actor, inp, d))


@router.delete("/record-drafts/{id}", status_code=204)
def discard(id: str, db: DB, actor: Actor):
    d = draft_row(db, id, actor)
    bind_media(db, actor, [], "draft", d.id)
    db.delete(d)
    return Response(status_code=204)


@router.post("/record-drafts/{id}/publish")
def publish_draft(id: str, request: Request, db: DB, actor: Actor):
    ticket = receipt(db, actor, request, {"id": id})
    if ticket and ticket.resource_id:
        return record_dict(db, owned(db, ticket.resource_id, actor), actor)
    d = draft_row(db, id, actor)
    check_version(d, request)
    src = owned(db, d.source_record_id, actor) if d.source_record_id else None
    if src:
        settle_expiry(db, src)
    if src and src.version != d.base_version:
        fail(412, "原记录已修改，草稿已保留，请查看最新版")
    if src:
        src.version += 1
    item = write(db, actor, parse_input({**d.payload, "media_ids": d.media_ids}), src, draft_id=d.id)
    if ticket:
        ticket.resource_id = item.id
    db.delete(d)
    return record_dict(db, item, actor)
