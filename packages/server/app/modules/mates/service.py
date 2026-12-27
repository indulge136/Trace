from collections import Counter
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import core
from app.core import (
    Place,
    Record,
    User,
    ancestor_ids,
    blocked,
    blocked_ids,
    descendant_ids,
    distance_m,
    fail,
    get_place,
    place_dict,
    public_user,
    utc,
)

from .models import MatePost, MateReply, Topic, TopicName
from .schedule import Window, is_expired, next_overlap
from .schemas import MateSearch, MealDay, MealWeek, MealWeekQuery
from .topics import canonical_topics, named_topic, normalize_topic, normalized

windows_adapter = TypeAdapter(list[Window])


def deadline(post: MatePost) -> datetime | None:
    return utc(post.expires_at) if post.expires_at else None


def actual_status(post: MatePost, now: datetime) -> str:
    if post.state == "closed":
        return "closed"
    if is_expired(windows_adapter.validate_python(post.windows), now, deadline(post)):
        return "expired"
    return post.state


def public_location(db: Session, node_id: str | None) -> Place | None:
    if not node_id:
        return None
    node = db.get(Place, node_id)
    while node and node.scope == "public" and node.status == "merged" and node.merged_into:
        node = db.get(Place, node.merged_into)
    if node and node.scope == "public" and node.status == "active":
        return node
    return None


def source_for(db: Session, post: MatePost, viewer: User | None) -> dict | None:
    if not post.source_record_id or post.mode == "online":
        return None
    from app.modules.records import record_dict

    record = db.get(Record, post.source_record_id)
    if not record or record.status != "active" or record.current_visibility != "public":
        return None
    if record.display_location_id != post.node_id:
        return None
    return record_dict(db, record, viewer, public=True)


def authorized_post(db: Session, post: MatePost | None, viewer: User | None) -> bool:
    if not post or post.status != "active":
        return False
    author = db.get(User, post.author_id)
    return bool(
        author and author.status == "active" and not blocked(db, viewer.id if viewer else None, author.id)
    )


def load_post(db: Session, post_id: str, viewer: User | None, *, lock: bool = False) -> MatePost:
    stmt = select(MatePost).where(MatePost.id == post_id)
    post = db.scalar(stmt.with_for_update() if lock else stmt)
    if not authorized_post(db, post, viewer):
        fail(404, "这条邀请暂时无法查看")
    return post


def visible_roots(viewer_blocks: set[str]):
    return (
        select(MateReply)
        .join(User, User.id == MateReply.author_id)
        .where(
            MateReply.root_id.is_(None),
            MateReply.status == "active",
            User.status == "active",
            MateReply.author_id.not_in(viewer_blocks),
        )
    )


def mate_dict(db: Session, post: MatePost, viewer: User | None) -> dict | None:
    if not authorized_post(db, post, viewer):
        return None
    author = db.get(User, post.author_id)
    node = public_location(db, post.node_id)
    roots = db.scalars(visible_roots(blocked_ids(db, viewer)).where(MateReply.post_id == post.id)).all()
    mine = bool(viewer and viewer.id == post.author_id)
    my_root = next((root.id for root in roots if viewer and root.author_id == viewer.id), None)
    source = source_for(db, post, viewer)
    status = actual_status(post, core.now())
    return {
        "id": post.id,
        "title": post.title,
        "body": post.body,
        "mode": post.mode,
        "meal_type": post.meal_type,
        "author": public_user(author),
        "node": place_dict(node),
        "node_id": node.id if node else None,
        "source_record_id": source["id"] if source else None,
        "source_record": source,
        "topics": canonical_topics(db, post.topics),
        "preferences": canonical_topics(db, post.preferences),
        "people_min": post.people_min,
        "people_max": post.people_max,
        "windows": post.windows,
        "expires_at": deadline(post),
        "status": status,
        "state": post.state,
        "version": post.version,
        "created_at": utc(post.created_at),
        "updated_at": utc(post.updated_at),
        "responder_count": len(roots),
        "my_root_id": my_root,
        "can_manage": mine,
        "can_reply": bool(viewer and not mine and not my_root and status == "open"),
    }


def topic_keys(db: Session, ids: list[str], names: list[str]) -> set[str]:
    keys = {normalize_topic(db, key) for key in ids}
    for name in names:
        topic = named_topic(db, name)
        # An unknown requested term must not silently broaden a filtered search.
        keys.add(topic.id if topic else "missing:" + normalized(name))
    return keys


def recent_topics(db: Session, viewer: User | None, now: datetime) -> set[str]:
    if not viewer or not viewer.settings.get("personalization", False):
        return set()
    groups = db.scalars(
        select(Record.topics)
        .where(
            Record.author_id == viewer.id,
            Record.status == "active",
            Record.visibility == "public",
            Record.share_active,
            Record.occurred_at >= now - timedelta(days=90),
            Record.occurred_at <= now,
        )
        .order_by(Record.occurred_at.desc())
    )
    counts = Counter(t["id"] for group in groups for t in group if t.get("id"))
    return {key for key, _ in counts.most_common(20)}


class Geography:
    def __init__(self, db: Session, query: MateSearch):
        self.query = query
        self.inside = set()
        self.covering = set()
        if query.node_id and query.mode != "online":
            node = get_place(db, query.node_id)
            self.inside = descendant_ids(db, node.id)
            if query.include_ancestor_posts:
                self.covering = ancestor_ids(db, node.id) - self.inside

    def qualify(self, post: MatePost, node: Place | None) -> tuple[str | None, float | None]:
        query = self.query
        if query.mode == "online":
            return ("线上参与" if post.mode != "offline" else None), None
        if post.mode == "online":
            return ("线上参与" if query.mode == "all" else None), None
        # The online branch of an either post is independent of the offline radius.
        fallback = "线上参与" if query.mode == "all" and post.mode == "either" else None
        if not query.node_id and not query.center:
            return ("线下参与" if query.mode == "offline" else ""), None
        if not node:
            if not post.node_id and query.include_unspecified_location and not fallback:
                return "地点可商量", None
            return fallback, None
        if query.center:
            if node.kind == "place" and node.lat is not None and node.lon is not None:
                distance = distance_m(node.lat, node.lon, query.center.lat, query.center.lon)
                if distance <= query.radius_m:
                    return f"相距约 {round(distance)} 米", distance
            return fallback, None
        if node.id in self.inside:
            return "在所选范围内", None
        if node.id in self.covering:
            return (fallback or "区域覆盖"), None
        return fallback, None


def find_matches(db: Session, viewer: User | None, query: MateSearch, *, exclude_own: bool = True):
    now = core.now()
    geo = Geography(db, query)
    topics = topic_keys(db, query.topic_ids, query.topic_names)
    required = topic_keys(db, query.required_preference_ids, query.required_preference_names)
    preferences = topic_keys(db, query.preference_ids, query.preference_names) - required
    interests = recent_topics(db, viewer, now)
    keyword = normalized(query.q)
    hidden = blocked_ids(db, viewer)
    if viewer and exclude_own and not query.author_id:
        hidden.add(viewer.id)
    stmt = (
        select(MatePost)
        .join(User, User.id == MatePost.author_id)
        .where(
            MatePost.status == "active",
            MatePost.state == "open",
            User.status == "active",
            MatePost.author_id.not_in(hidden),
            (MatePost.expires_at.is_(None) | (MatePost.expires_at > now)),
        )
    )
    if query.author_id:
        stmt = stmt.where(MatePost.author_id == query.author_id)
    if query.meal_type:
        stmt = stmt.where(MatePost.meal_type == query.meal_type)
    elif query.meals_only:
        stmt = stmt.where(MatePost.meal_type.is_not(None))
    if query.mode != "all":
        stmt = stmt.where(MatePost.mode.in_([query.mode, "either"]))
    matching_names = set()
    if keyword:
        matching_names = set(
            db.scalars(
                select(TopicName.topic_id).where(TopicName.normalized_name.contains(keyword, autoescape=True))
            )
        )
    disabled = set(db.scalars(select(Topic.id).where(Topic.status != "active")))
    results = []
    for post in db.scalars(stmt):
        terms = {item["id"] for item in post.topics} - disabled
        styles = {item["id"] for item in post.preferences} - disabled
        matched_ids = terms & topics
        if topics and (not matched_ids or (query.topic_match == "all" and matched_ids != topics)):
            continue
        if not required.issubset(styles):
            continue
        node = public_location(db, post.node_id)
        if keyword and not matching_names.intersection(terms | styles):
            text = " ".join([post.title or "", post.body, post.meal_type or "", node.name if node else ""])
            if keyword not in normalized(text):
                continue
        geographic, distance = geo.qualify(post, node)
        if geographic is None:
            continue
        windows = windows_adapter.validate_python(post.windows)
        expiry = deadline(post)
        if is_expired(windows, now, expiry):
            continue
        flexible = bool(query.time_ranges and not windows)
        overlap = None
        if flexible:
            if not query.include_flexible or not any(
                item.end_at > now and (not expiry or item.start_at < expiry) for item in query.time_ranges
            ):
                continue
        elif query.time_ranges:
            overlap = next_overlap(windows, query.time_ranges, now, expiry, query.min_overlap_min)
            if not overlap:
                continue
        reasons = [item["name"] for item in post.topics if item["id"] in matched_ids]
        reasons.extend(item["name"] for item in post.preferences if item["id"] in preferences | required)
        if geographic:
            reasons.append(geographic)
        if flexible:
            reasons.append("时间可商量")
        if overlap:
            reasons.append(f"共同空闲 {int((overlap[1] - overlap[0]).total_seconds() // 60)} 分钟")
        common = len(terms & interests)
        if common:
            reasons.append("符合你的公开兴趣")
        ordered = (-utc(post.created_at).timestamp(), post.id)
        if query.sort == "distance":
            ordered = (distance if distance is not None else float("inf"), *ordered)
        elif query.sort == "recommended":
            relaxed = flexible or geographic in ("区域覆盖", "地点可商量")
            ordered = (relaxed, -len(matched_ids), -len(styles & preferences), -min(3, common), *ordered)
        results.append(
            (
                ordered,
                post,
                {
                    "match_reasons": reasons,
                    "matched_topic_ids": sorted(matched_ids),
                    "distance_m": round(distance) if distance is not None else None,
                    "next_overlap": {"start_at": overlap[0], "end_at": overlap[1]} if overlap else None,
                },
            )
        )
    return sorted(results, key=lambda row: row[0])


def meal_week(db: Session, viewer: User | None, query: MealWeekQuery) -> MealWeek:
    """Count distinct open meals per local day using the same criteria as the board."""
    now = core.now()
    zone = ZoneInfo(query.timezone)
    today = now.astimezone(zone).date()
    # Compute both boundaries in the local zone. DST days need not be 24 hours long.
    edges = [
        datetime.combine(today + timedelta(days=i), time.min, zone).astimezone(UTC)
        for i in range(8)
    ]
    days = [
        MealDay(day=today + timedelta(days=i), start_at=edges[i], end_at=edges[i + 1])
        for i in range(7)
    ]
    # The table replaces just the time and meal selectors. Keep place, topic and style constraints.
    criteria = query.filters.model_copy(update={
        "meals_only": True, "mode": "offline", "meal_type": None, "time_ranges": [],
    })
    flexible_count = 0
    for _, post, _ in find_matches(db, viewer, criteria):
        windows = windows_adapter.validate_python(post.windows)
        if not windows:
            flexible_count += 1
            continue
        expires = deadline(post)
        for day in days:
            if next_overlap(windows, [day], now, expires, 0):
                day.counts[post.meal_type] = day.counts.get(post.meal_type, 0) + 1
    return MealWeek(days=days, flexible_count=flexible_count)


def search_mates(
    db: Session, viewer: User | None, q: str = "", node_id: str | None = None, author_id: str | None = None
) -> list[dict]:
    # Global search and profiles expose the same meal board as the main feed.
    query = MateSearch(q=q, node_id=node_id, author_id=author_id, mode="offline", meals_only=True)
    results = find_matches(db, viewer, query, exclude_own=False)
    return [data | match for _, post, match in results if (data := mate_dict(db, post, viewer))]
