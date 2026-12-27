from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import core
from app.core import (
    DB,
    Actor,
    User,
    Viewer,
    blocked,
    blocked_ids,
    check_version,
    fail,
    get_place,
    notify,
    page,
    public_user,
    row_key,
    utc,
)

from .interpret import ParseIntent, interpret
from .models import MatePost, MateReply
from .schemas import MateSearch, MealWeek, MealWeekQuery, NewPost, NewReply, PostPatch, PostStatus, ReplyPatch
from .service import (
    actual_status,
    find_matches,
    load_post,
    mate_dict,
    meal_week,
    source_for,
    visible_roots,
)
from .topics import normalize_topic, resolve_topics

router = APIRouter(tags=["mates"])


def own_post(db: Session, post_id: str, actor: User) -> MatePost:
    post = load_post(db, post_id, actor, lock=True)
    if post.author_id != actor.id:
        fail(403, "只有发布者可以管理这条帖子")
    return post


def update_fields(db: Session, post: MatePost, payload: PostPatch, actor: User) -> None:
    fields = payload.model_fields_set
    for key in ("title", "body", "mode", "people_min", "people_max", "meal_type"):
        if key in fields:
            setattr(post, key, getattr(payload, key))
    if post.meal_type:
        if "mode" in fields and post.mode != "offline":
            fail(422, "饭约请选择线下见面，地点可以稍后商量")
        post.mode = "offline"
    if post.people_min and post.people_max and post.people_min > post.people_max:
        fail(422, "人数下限不能超过上限")
    if "expires_at" in fields:
        post.expires_at = utc(payload.expires_at) if payload.expires_at else None
    if "windows" in fields:
        post.windows = [window.model_dump(mode="json", exclude_none=True) for window in payload.windows or []]
    for key in ("topics", "preferences"):
        if key in fields:
            setattr(post, key, resolve_topics(db, getattr(payload, key) or []))
    if post.mode == "online":
        post.node_id = None
        post.source_record_id = None
        return
    if "node_id" in fields:
        selected = get_place(db, payload.node_id).id if payload.node_id else None
        if selected != post.node_id:
            post.source_record_id = None
        post.node_id = selected
    if "source_record_id" in fields:
        post.source_record_id = payload.source_record_id
        if post.source_record_id and not source_for(db, post, actor):
            fail(422, "引用的足迹已失效或地点不一致，请移除引用后重试")


@router.post("/mates", status_code=201)
def create_mate(payload: NewPost, request: Request, db: DB, actor: Actor):
    ticket = core.receipt(db, actor, request, payload.model_dump(mode="json"))
    if ticket and ticket.resource_id:
        return mate_dict(db, load_post(db, ticket.resource_id, actor), actor)
    post = MatePost(author_id=actor.id, body=payload.body, mode=payload.mode)
    update_fields(db, post, payload, actor)
    db.add(post)
    db.flush()
    if actual_status(post, core.now()) == "expired":
        fail(422, "可约时间已经过去，请调整时间或截止日期")
    if ticket:
        ticket.resource_id = post.id
    return mate_dict(db, post, actor)


@router.post("/mates/interpret")
def suggest_conditions(payload: ParseIntent, db: DB):
    return interpret(db, payload)


@router.post("/mates/week")
def weekly_meals(payload: MealWeekQuery, db: DB, viewer: Viewer) -> MealWeek:
    return meal_week(db, viewer, payload)


@router.post("/mates/search")
def filter_mates(payload: MateSearch, db: DB, viewer: Viewer):
    results = page(
        find_matches(db, viewer, payload),
        payload.cursor,
        payload.limit,
        filters=payload.model_dump(exclude={"limit", "cursor"}),
        key=lambda row: row_key(row[1]),
    )
    results["items"] = [
        data | match for _, post, match in results["items"] if (data := mate_dict(db, post, viewer))
    ]
    return results


@router.get("/me/mates")
def own_mates(
    db: DB,
    actor: Actor,
    scope: Literal["created", "replied"] = "created",
    collection: Literal["all", "meals", "legacy"] = "all",
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
):
    hidden = blocked_ids(db, actor)
    stmt = (
        select(MatePost)
        .join(User, User.id == MatePost.author_id)
        .where(MatePost.status == "active", User.status == "active", MatePost.author_id.not_in(hidden))
    )
    if collection == "meals":
        stmt = stmt.where(MatePost.meal_type.is_not(None))
    elif collection == "legacy":
        stmt = stmt.where(MatePost.meal_type.is_(None))
    if scope == "created":
        stmt = stmt.where(MatePost.author_id == actor.id)
    else:
        mine = select(MateReply.post_id).where(
            MateReply.root_id.is_(None), MateReply.author_id == actor.id, MateReply.status == "active"
        )
        stmt = stmt.where(MatePost.id.in_(mine))
    rows = list(db.scalars(stmt.order_by(MatePost.created_at.desc(), MatePost.id)))
    results = page(rows, cursor, limit)
    results["items"] = [mate_dict(db, post, actor) for post in results["items"]]
    return results


@router.get("/mates/{post_id}")
def read_mate(post_id: str, db: DB, viewer: Viewer):
    return mate_dict(db, load_post(db, post_id, viewer), viewer)


@router.patch("/mates/{post_id}")
def edit_mate(post_id: str, payload: PostPatch, request: Request, db: DB, actor: Actor):
    post = own_post(db, post_id, actor)
    check_version(post, request)
    tracked = (
        "meal_type",
        "mode",
        "node_id",
        "windows",
        "topics",
        "preferences",
        "expires_at",
        "people_min",
        "people_max",
    )
    previous = [getattr(post, key) for key in tracked]
    update_fields(db, post, payload, actor)
    db.flush()
    if previous != [getattr(post, key) for key in tracked]:
        for reply in db.scalars(visible_roots(blocked_ids(db, actor)).where(MateReply.post_id == post.id)):
            notify(db, reply.author_id, actor.id, "mate", post.id, "你回应过的邀请更新了约定条件")
    return mate_dict(db, post, actor)


@router.put("/mates/{post_id}/status")
def change_mate(post_id: str, payload: PostStatus, request: Request, db: DB, actor: Actor):
    post = own_post(db, post_id, actor)
    check_version(post, request)
    post.state = payload.status
    if post.state != "closed" and actual_status(post, core.now()) == "expired":
        fail(409, "请先更新已过期的时间条件，再恢复邀请")
    db.flush()
    return mate_dict(db, post, actor)


@router.delete("/mates/{post_id}", status_code=204)
def delete_mate(post_id: str, request: Request, db: DB, actor: Actor):
    post = own_post(db, post_id, actor)
    check_version(post, request)
    post.status = "deleted"
    return Response(status_code=204)


def reply_dict(db: Session, reply: MateReply) -> dict:
    return {
        "id": reply.id,
        "post_id": reply.post_id,
        "root_id": reply.root_id,
        "author": public_user(db.get(User, reply.author_id)),
        "body": reply.body,
        "topic_id": reply.topic_id,
        "topic_label": reply.topic_label_snapshot,
        "version": reply.version,
        "created_at": utc(reply.created_at),
        "updated_at": utc(reply.updated_at),
    }


def load_reply(db: Session, post_id: str, reply_id: str, actor: User) -> MateReply:
    reply = db.get(MateReply, reply_id)
    if not reply or reply.status != "active":
        fail(404, "这条回应已不可见")
    if reply.post_id != post_id:
        fail(422, "请选择这条帖子中的回应")
    author = db.get(User, reply.author_id)
    if author.status != "active" or blocked(db, actor.id, reply.author_id):
        fail(404, "这条回应已不可见")
    return reply


def set_reply_topic(db: Session, post: MatePost, reply: MateReply, topic_id: str | None) -> None:
    if not topic_id:
        reply.topic_id = None
        reply.topic_label_snapshot = None
        return
    key = normalize_topic(db, topic_id)
    current = next((t for t in post.topics if t["id"] == key), None)
    if not current:
        fail(422, "请选择当前帖子中的主题")
    reply.topic_id = key
    reply.topic_label_snapshot = current["name"]


@router.get("/mates/{post_id}/replies")
def mate_replies(
    post_id: str,
    db: DB,
    viewer: Viewer,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    root_id: str | None = None,
):
    load_post(db, post_id, viewer)
    hidden = blocked_ids(db, viewer)
    stmt = visible_roots(hidden).where(MateReply.post_id == post_id)
    if root_id:
        stmt = stmt.where(MateReply.id == root_id)
    roots = list(db.scalars(stmt.order_by(MateReply.created_at.desc(), MateReply.id)))
    results = page(roots, cursor, limit)
    threads = {root.id: reply_dict(db, root) | {"replies": []} for root in results["items"]}
    children = (
        select(MateReply)
        .join(User, User.id == MateReply.author_id)
        .where(
            MateReply.root_id.in_(threads.keys()),
            MateReply.status == "active",
            User.status == "active",
            MateReply.author_id.not_in(hidden),
        )
        .order_by(MateReply.created_at, MateReply.id)
    )
    for child in db.scalars(children):
        threads[child.root_id]["replies"].append(reply_dict(db, child))
    results["items"] = list(threads.values())
    return results


@router.post("/mates/{post_id}/replies", status_code=201)
def respond(post_id: str, payload: NewReply, request: Request, db: DB, actor: Actor):
    ticket = core.receipt(db, actor, request, payload.model_dump(mode="json"))
    post = load_post(db, post_id, actor, lock=True)
    if ticket and ticket.resource_id:
        existing = load_reply(db, post.id, ticket.resource_id, actor)
        if existing.root_id:
            load_reply(db, post.id, existing.root_id, actor)
        return reply_dict(db, existing)
    status = actual_status(post, core.now())
    if status in {"closed", "expired"} or (status == "paused" and not payload.root_id):
        fail(409, "该帖当前不接受新回应", "RECRUITMENT_STOPPED")
    if payload.root_id:
        root = load_reply(db, post.id, payload.root_id, actor)
        if root.root_id:
            fail(422, "请回复对应的主讨论")
        if actor.id not in (post.author_id, root.author_id):
            fail(403, "仅楼主和这条回应的作者可以继续讨论")
        recipient = post.author_id if actor.id == root.author_id else root.author_id
    else:
        if actor.id == post.author_id:
            fail(403, "楼主可在已有回应下回复")
        recipient = post.author_id
    reply = MateReply(post_id=post.id, author_id=actor.id, root_id=payload.root_id, body=payload.body)
    set_reply_topic(db, post, reply, payload.topic_id)
    db.add(reply)
    try:
        db.flush()
    except IntegrityError:
        fail(409, "你已经回应过，请在原讨论中继续交流", "DUPLICATE_REPLY")
    if ticket:
        ticket.resource_id = reply.id
    notify(
        db,
        recipient,
        actor.id,
        "reply",
        reply.id,
        "你的回应有了新回复" if payload.root_id else ("有人想和你一起吃饭" if post.meal_type else "有人回应了你的邀请"),
    )
    return reply_dict(db, reply)


def editable_reply(db: Session, reply_id: str, actor: User) -> tuple[MatePost, MateReply]:
    post_id = db.scalar(select(MateReply.post_id).where(MateReply.id == reply_id))
    if not post_id:
        fail(404, "回应不存在")
    post = load_post(db, post_id, actor, lock=True)
    reply = load_reply(db, post_id, reply_id, actor)
    if reply.root_id:
        load_reply(db, post_id, reply.root_id, actor)
    if reply.author_id != actor.id:
        fail(403, "只有作者可以管理回应")
    return post, reply


@router.patch("/mate-replies/{reply_id}")
def edit_reply(reply_id: str, payload: ReplyPatch, request: Request, db: DB, actor: Actor):
    post, reply = editable_reply(db, reply_id, actor)
    check_version(reply, request)
    if "topic_id" in payload.model_fields_set and payload.topic_id != reply.topic_id:
        set_reply_topic(db, post, reply, payload.topic_id)
    reply.body = payload.body
    db.flush()
    return reply_dict(db, reply)


@router.delete("/mate-replies/{reply_id}", status_code=204)
def delete_reply(reply_id: str, request: Request, db: DB, actor: Actor):
    _, reply = editable_reply(db, reply_id, actor)
    check_version(reply, request)
    reply.status = "deleted"
    return Response(status_code=204)
