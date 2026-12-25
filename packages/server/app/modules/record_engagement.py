"""Interactions on records, projected for the requesting reader."""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    ForeignKey,
    Index,
    UniqueConstraint,
    case,
    delete,
    exists,
    func,
    or_,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core import (
    DB,
    Actor,
    Base,
    Block,
    Entity,
    Favorite,
    Notification,
    Record,
    User,
    Viewer,
    blocked_ids,
    fail,
    notify,
    page,
    public_user,
    receipt,
    utc,
)

router = APIRouter(tags=["足迹互动"])


class RecordLike(Entity, Base):
    __tablename__ = "record_likes"
    __table_args__ = (UniqueConstraint("record_id", "user_id"),)
    record_id: Mapped[str] = mapped_column(ForeignKey("records.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class RecordComment(Entity, Base):
    __tablename__ = "record_comments"
    __table_args__ = (Index("ix_record_comments_thread", "record_id", "status", "created_at", "id"),)
    record_id: Mapped[str] = mapped_column(ForeignKey("records.id"))
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str]
    # A later change to the record's audience cannot publish a personal comment.
    visibility: Mapped[str] = mapped_column(default="public")
    status: Mapped[str] = mapped_column(default="active")


class CommentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=2000)


class Engagement(BaseModel):
    liked: bool
    favorited: bool
    like_count: int
    favorite_count: int
    comment_count: int


def accessible_record(db, record_id, viewer, *, lock=False):
    from app.modules.records import can_read

    record = db.get(Record, record_id, with_for_update=lock)
    if not can_read(db, record, viewer):
        fail(404, "这条记录暂时无法查看")
    return record


def activity_filters(viewer, hidden):
    """Apply identical account, block and audience rules to totals and comment bodies."""
    from app.modules.records import Recipient

    visitor = viewer.id if viewer else None
    author_block = exists().where(
        or_(
            (Block.blocker_id == Record.author_id) & (Block.blocked_id == User.id),
            (Block.blocker_id == User.id) & (Block.blocked_id == Record.author_id),
        )
    )
    recipient = exists().where(Recipient.record_id == Record.id, Recipient.user_id == User.id)
    return (
        Record.status == "active",
        User.status == "active",
        User.id.not_in(hidden),
        ~author_block,
        # Only the record owner may see other recipients' contributions.
        or_(Record.visibility == "public", User.id == visitor, (Record.author_id == visitor) & recipient),
    )


def comment_filters():
    return RecordComment.status == "active", RecordComment.visibility == Record.visibility


def engagement_map(db, record_ids, viewer, *, hidden=None):
    """Batch all counters for an already authorised feed, including zero-count records."""
    result = {
        key: dict(liked=False, favorited=False, like_count=0, favorite_count=0, comment_count=0)
        for key in record_ids
    }
    if not result:
        return result
    visitor = viewer.id if viewer else None
    filters = activity_filters(viewer, blocked_ids(db, viewer) if hidden is None else hidden)
    for model, target, user, count_key, flag, conditions in (
        (RecordLike, RecordLike.record_id, RecordLike.user_id, "like_count", "liked", ()),
        (
            Favorite,
            Favorite.target_id,
            Favorite.user_id,
            "favorite_count",
            "favorited",
            (Favorite.kind == "record",),
        ),
        (
            RecordComment,
            RecordComment.record_id,
            RecordComment.author_id,
            "comment_count",
            None,
            comment_filters(),
        ),
    ):
        query = (
            select(Record.id, func.count(), func.max(case((User.id == visitor, 1), else_=0)))
            .select_from(Record)
            .join(model, target == Record.id)
            .join(User, user == User.id)
            .where(Record.id.in_(list(result)), *filters, *conditions)
            .group_by(Record.id)
        )
        for key, count, mine in db.execute(query):
            result[key][count_key] = count
            if flag:
                result[key][flag] = bool(mine)
    return result


def revoke_engagement(db, record_id, user_id):
    """Detach private feedback when its sender loses their share."""
    db.execute(delete(RecordLike).filter_by(record_id=record_id, user_id=user_id))
    comments = select(RecordComment.id).filter_by(
        record_id=record_id, author_id=user_id, visibility="selected"
    )
    db.execute(
        delete(Notification).where(
            Notification.actor_id == user_id,
            or_(
                (Notification.kind == "record_like") & (Notification.target_id == record_id),
                (Notification.kind == "record_comment") & Notification.target_id.in_(comments),
            ),
        )
    )
    db.execute(delete(RecordComment).filter_by(record_id=record_id, author_id=user_id, visibility="selected"))


def set_like(db, actor, record_id, enabled):
    record = accessible_record(db, record_id, actor, lock=True)
    key = dict(record_id=record.id, user_id=actor.id)
    current = db.scalar(select(RecordLike).filter_by(**key))
    if enabled and not current:
        db.add(RecordLike(**key))
        notify(db, record.author_id, actor.id, "record_like", record.id, "赞了你的记录")
    elif not enabled and current:
        db.delete(current)
        db.execute(delete(Notification).filter_by(kind="record_like", actor_id=actor.id, target_id=record.id))
    return engagement_map(db, [record.id], actor)[record.id]


@router.put("/records/{id}/like", response_model=Engagement)
def like_record(id: str, db: DB, actor: Actor):
    return set_like(db, actor, id, True)


@router.delete("/records/{id}/like", response_model=Engagement)
def unlike_record(id: str, db: DB, actor: Actor):
    return set_like(db, actor, id, False)


def comment_dict(row, author, record, viewer):
    return {
        "id": row.id,
        "author": public_user(author),
        "body": row.body,
        "created_at": utc(row.created_at),
        "can_delete": bool(viewer and viewer.id in (record.author_id, row.author_id)),
    }


@router.get("/records/{id}/comments")
def comments(id: str, db: DB, viewer: Viewer, cursor: str | None = None, limit: int = 20):
    record = accessible_record(db, id, viewer)
    stmt = (
        select(RecordComment, User)
        .join(User, User.id == RecordComment.author_id)
        .join(Record, Record.id == RecordComment.record_id)
        .where(Record.id == id, *activity_filters(viewer, blocked_ids(db, viewer)), *comment_filters())
        .order_by(RecordComment.created_at.desc(), RecordComment.id.desc())
    )
    rows = [comment_dict(row, user, record, viewer) for row, user in db.execute(stmt)]
    return {**page(rows, cursor, limit), "total": len(rows)}


@router.post("/records/{id}/comments", status_code=201)
def add_comment(id: str, payload: CommentInput, db: DB, actor: Actor, request: Request):
    record = accessible_record(db, id, actor, lock=True)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        row = db.get(RecordComment, ticket.resource_id)
        if not row or row.status != "active" or row.visibility != record.visibility:
            fail(404, "评论暂时无法查看")
    else:
        row = RecordComment(record_id=id, author_id=actor.id, body=payload.body, visibility=record.visibility)
        db.add(row)
        db.flush()
        if ticket:
            ticket.resource_id = row.id
        notify(db, record.author_id, actor.id, "record_comment", row.id, "评论了你的记录")
    return comment_dict(row, actor, record, actor)


@router.delete("/records/{id}/comments/{comment_id}", status_code=204)
def remove_comment(id: str, comment_id: str, db: DB, actor: Actor):
    record = accessible_record(db, id, actor, lock=True)
    comment = db.get(RecordComment, comment_id, with_for_update=True)
    if (
        not comment
        or comment.record_id != record.id
        or comment.visibility != record.visibility
        or comment.status != "active"
        or actor.id not in (comment.author_id, record.author_id)
    ):
        fail(404, "这条评论不可用")
    comment.status = "deleted"
    db.execute(delete(Notification).filter_by(kind="record_comment", target_id=comment.id))
    return Response(status_code=204)
