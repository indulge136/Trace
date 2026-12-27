from collections import defaultdict
from datetime import date, timedelta
from math import inf
from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select, text

from app.core import (
    DB,
    Place,
    Record,
    User,
    Viewer,
    blocked_ids,
    descendant_ids,
    distance_m,
    fail,
    get_place,
    now,
    page,
    place_dict,
    public_user,
    utc,
)

from .directory import detail, find_places, norm, rank_place
from .questions import search_questions, state_of, visible_questions
from .schemas import Discovery, DiscoveryFeed

router = APIRouter(tags=["发现与搜索"])


def visible_records(db: DB, viewer: User | None, node_ids: set[str] | None = None, *, exclude_own=False):
    from app.modules.records import public_cards

    stmt = select(Record).where(Record.visibility == "public", Record.status == "active", Record.share_active)
    if exclude_own and viewer:
        stmt = stmt.where(Record.author_id != viewer.id)
    if node_ids is not None:
        stmt = stmt.where(Record.display_location_id.in_(node_ids))
    yield from public_cards(
        db, db.scalars(stmt.order_by(Record.occurred_at.desc(), Record.id.desc())), viewer
    )


def matches(item: dict, needle: str, topics: set[str]) -> bool:
    tags = item.get("topics", [])
    if topics and not any(tag.get("id") in topics for tag in tags):
        return False
    if not needle:
        return True
    fields = [item["body"], *(t["name"] for t in tags)]
    if "relay" in item:
        fields.append(item["relay"]["prompt"])
    return any(needle in norm(text) for text in fields)


@router.get("/search")
def search(
    db: DB,
    viewer: Viewer,
    q: str = "",
    scope: str = "places",
    node_id: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
    topic_id: str | None = None,
    record_kind: Literal["review", "note"] | None = None,
    has_media: bool = False,
    since: date | None = None,
    until: date | None = None,
    max_cost_minor: int | None = None,
    max_wait_min: int | None = None,
):
    from app.modules.mates import search_mates, topics_list

    needle = norm(q)
    kinds = ("places", "records", "questions", "mates", "topics", "users")
    if scope not in (*kinds, "all"):
        fail(422, "请选择正确的搜索类别")
    groups = {}
    if scope in ("places", "all"):
        groups["places"] = find_places(db, viewer, q, node_id=node_id)
    if scope in ("records", "all"):
        nodes = descendant_ids(db, get_place(db, node_id).id) if node_id else None
        groups["records"] = []
        for _, card in visible_records(db, viewer, nodes):
            if record_kind and card["kind"] != record_kind:
                continue
            if has_media and not card["media_ids"]:
                continue
            day = date.fromisoformat(card["occurred_at"])
            if (since and day < since) or (until and day > until):
                continue
            info = card["experience"] or {}
            if max_cost_minor is not None and (
                info.get("currency", "CNY") != "CNY"
                or info.get("cost_minor") is None
                or info["cost_minor"] > max_cost_minor
            ):
                continue
            if max_wait_min is not None and (info.get("wait_min") is None or info["wait_min"] > max_wait_min):
                continue
            if matches(card, needle, {topic_id} if topic_id else set()):
                groups["records"].append(card)
    if scope in ("questions", "all"):
        groups["questions"] = search_questions(db, viewer, q, node_id)
    if scope in ("mates", "all"):
        groups["mates"] = search_mates(db, viewer, q, node_id)
    if scope in ("topics", "all"):
        groups["topics"] = topics_list(db, q)
    if scope in ("users", "all"):
        denied = blocked_ids(db, viewer)
        users = db.scalars(select(User).where(User.status == "active", User.id.not_in(denied)))
        groups["users"] = [public_user(u) for u in users if needle and norm(u.handle) == needle]
    if scope == "all":
        return page([{**row, "scope": key} for key, rows in groups.items() for row in rows], cursor, limit)
    return page(groups[scope], cursor, limit)


def selected_nodes(db: DB, options: Discovery):
    stmt = select(Place).where(Place.status == "active", Place.scope == "public")
    if options.node_id:
        node = get_place(db, options.node_id)
        stmt = stmt.where(Place.id.in_(descendant_ids(db, node.id)))
    if options.kind in ("area", "city", "place"):
        stmt = stmt.where(Place.kind == options.kind)
    if options.bounds or options.radius_m:
        stmt = stmt.where(Place.kind == "place", Place.lat.is_not(None), Place.lon.is_not(None))
    if options.bounds:
        b = options.bounds
        longitude = (
            Place.lon.between(b.west, b.east)
            if b.west <= b.east
            else (Place.lon >= b.west) | (Place.lon <= b.east)
        )
        stmt = stmt.where(Place.lat.between(b.south, b.north), longitude)
    if options.radius_m and db.get_bind().dialect.name == "postgresql":
        # Match the GiST expression in 0002_geo. Allow for spheroid vs sphere
        # differences before applying the same boundary rule on both engines.
        stmt = stmt.where(
            text("""ST_DWithin(
            ST_SetSRID(ST_MakePoint(lon, lat),4326)::geography,
            ST_SetSRID(ST_MakePoint(:cx, :cy),4326)::geography,
            :coarse_radius)""")
        ).params(cx=options.center.lon, cy=options.center.lat, coarse_radius=options.radius_m * 1.01)
    for place in db.scalars(stmt):
        distance = None
        if options.center and place.lat is not None and place.lon is not None:
            distance = distance_m(options.center.lat, options.center.lon, place.lat, place.lon)
            if options.radius_m and distance > options.radius_m:
                continue
        yield place, distance


def heat(card: dict, age: timedelta) -> float:
    """Rank visible interactions with a gradual decay and a small recency prior."""
    points = card["like_count"] + 2 * card["favorite_count"] + 3 * card["comment_count"]
    weeks = max(0, age.total_seconds()) / timedelta(weeks=1).total_seconds()
    return (1 + points) / (1 + weeks) ** 1.4


def viewport_cards(popular: list[dict], recent_notes: list[dict]) -> list[dict]:
    """Mix hot posts with new notes, then show each place once before its next post."""
    mixed = {}
    for index, card in enumerate(popular):
        mixed[card["id"]] = card
        if index < len(recent_notes):
            note = recent_notes[index]
            mixed[note["id"]] = note

    # Build the rounds before pagination so changing page size preserves the same order.
    counts = defaultdict(int)
    rounds = defaultdict(list)
    for card in mixed.values():
        place_id = card["place"]["id"]
        rounds[counts[place_id]].append(card)
        counts[place_id] += 1
    return [card for batch in rounds.values() for card in batch]


def collapse_relays(cards):
    """One map card per relay. Only use rows matching this viewport, search and viewer."""
    positions = {}
    result = []
    for card in cards:
        relay = card.get("relay")
        if relay and relay["id"] in positions:
            if card["id"] == relay["source_id"]:
                result[positions[relay["id"]]] = card
            continue
        if relay:
            positions[relay["id"]] = len(result)
        result.append(card)
    return result


@router.post("/discovery/feed")
def feed(body: DiscoveryFeed, db: DB, viewer: Viewer):
    """A post is the unit of discovery, even when several share one point."""
    from app.modules.mates import canonical_topics

    waiting = body.sort in ("pending", "unanswered")
    scoped = body.node_id or body.bounds or body.center or body.kind in ("place", "area", "city")
    nodes = {node.id: node for node, _ in selected_nodes(db, body)} if scoped or waiting else {}
    ids = set(nodes) if scoped or waiting else None
    needle = norm(body.q)
    topics = set(body.topic_ids)
    rows = []
    instant = now()
    if waiting:
        questions, answers = visible_questions(db, viewer, ids)
        for q in questions:
            if state_of(q) != "open" or answers[q.id]:
                continue
            card = {
                "kind": "question",
                "id": q.id,
                "author": public_user(db.get(User, q.asker_id)),
                "place": place_dict(nodes[q.node_id]),
                "body": q.body,
                "media_ids": q.media_ids,
                "topics": canonical_topics(db, q.topics),
                "created_at": utc(q.created_at),
            }
            rows.append((card, utc(q.created_at)))
    else:
        for record, card in visible_records(db, viewer, ids, exclude_own=body.sort == "nearby"):
            if body.kind in ("review", "note") and record.kind != body.kind:
                continue
            rows.append((card, utc(record.occurred_at)))

    map_view = body.sort == "hot" and body.bounds is not None
    recent_notes = []
    ranked = []
    for card, published in rows:
        place = card["place"]
        query = "" if place and needle in norm(place["name"]) else needle
        if not matches(card, query, topics):
            continue
        distance = None
        if body.center and place and place["kind"] == "place" and place.get("lat") is not None:
            distance = distance_m(body.center.lat, body.center.lon, place["lat"], place["lon"])
        if body.center and distance is None:
            continue
        card["distance_m"] = round(distance) if distance is not None else None
        if body.sort == "nearby":
            # Compare in hours. Give quiet posts up to six hours of headroom over busy ones.
            age_hours = (instant - published) / timedelta(hours=1)
            interactions = card["like_count"] + card["favorite_count"] + card["comment_count"]
            priority = age_hours + 24 * distance / body.radius_m + min(12, interactions) / 2
            score = int(card["kind"] == "note")
        else:
            by_distance = body.sort == "distance" or (body.center and card["kind"] == "question")
            priority = distance if by_distance else 0
            score = heat(card, instant - published) if not waiting and body.sort != "latest" else 0
        if map_view and card["kind"] == "note":
            recent_notes.append(card)
        ranked.append(((priority, -score, -published.timestamp(), card["id"]), card))
    ranked.sort(key=lambda row: row[0])
    cards = [card for _, card in ranked]
    if map_view:
        cards = viewport_cards(cards, recent_notes)
    if body.sort in ("nearby", "hot"):
        cards = collapse_relays(cards)
    result = page(
        cards,
        body.cursor,
        body.limit,
        filters=body.model_dump(exclude={"cursor", "limit"}),
    )
    result["range"] = detail(db, get_place(db, body.node_id)) if body.node_id else None
    return result


@router.post("/discovery/search")
def discover(body: Discovery, db: DB, viewer: Viewer):
    from app.modules.mates import canonical_topics

    nodes = list(selected_nodes(db, body))
    ids = {p.id for p, _ in nodes}
    topics = set(body.topic_ids)
    needle = norm(body.q)
    name_hits = {p.id for p, _ in nodes if rank_place(p, needle) is not None}
    instant = now()
    cutoff = instant - timedelta(days=30)
    reviews, pending = defaultdict(list), defaultdict(list)
    authors = defaultdict(set)
    times = {}
    review_times = {}
    representative = {}
    scores = {}
    # Attribute a record to its publicly displayed node only, even on the author's own screen.
    for record, card in visible_records(db, viewer, ids):
        node_id = record.display_location_id
        if body.kind in ("review", "note") and record.kind != body.kind:
            continue
        if not matches(card, "" if node_id in name_hits else needle, topics):
            continue
        reviews[node_id].append(card)
        times.setdefault(node_id, utc(record.occurred_at).timestamp())
        recent = utc(record.occurred_at) >= cutoff
        if record.kind == "review":
            review_times.setdefault(node_id, utc(record.occurred_at).timestamp())
            if recent:
                authors[node_id].add(record.author_id)
        score = heat(card, instant - utc(record.occurred_at))
        if node_id not in scores or score > scores[node_id]:
            scores[node_id] = score
            representative[node_id] = card
    questions, answers = visible_questions(db, viewer, ids)
    for question in questions:
        if state_of(question) != "open" or answers[question.id]:
            continue
        node_id = question.node_id
        question_card = {
            "id": question.id,
            "body": question.body,
            "topics": canonical_topics(db, question.topics),
            "created_at": utc(question.created_at),
        }
        if matches(question_card, "" if node_id in name_hits else needle, topics):
            pending[node_id].append(question_card)

    waiting = body.sort in ("pending", "unanswered")
    items = []
    for place, distance in nodes:
        key = place.id
        records = reviews[key]
        if waiting and not pending[key]:
            continue
        if body.kind in ("review", "note") and not records:
            continue
        if not records and not pending[key] and (topics or key not in name_hits):
            continue
        cover = representative.get(key)
        if body.sort == "latest" and records:
            cover = records[0]
        items.append(
            {
                **detail(db, place),
                "distance_m": round(distance) if distance is not None else None,
                "recent_author_count": len(authors[key]),
                "record_count": len(records),
                "cover": cover,
                "waiting_count": len(pending[key]),
                "question": pending[key][0] if pending[key] else None,
            }
        )

    def order(item):
        ident = item["id"]
        latest = times.get(ident, 0)
        if waiting:
            return (-item["question"]["created_at"].timestamp(), ident)
        if body.sort == "distance":
            return (item["distance_m"] if item["distance_m"] is not None else inf, -latest, ident)
        if body.sort == "latest":
            return (-latest, ident)
        return (-scores.get(ident, 0), -review_times.get(ident, latest), ident)

    items.sort(key=order)
    result = page(items, body.cursor, body.limit, filters=body.model_dump(exclude={"cursor", "limit"}))
    result["total"] = len(items)
    result["range"] = detail(db, get_place(db, body.node_id)) if body.node_id else None
    result["overview"] = reviews[body.node_id][:3] if body.node_id else []
    return result
