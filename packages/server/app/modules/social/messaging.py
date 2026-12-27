from typing import NamedTuple

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update

from app.core import (
    DB,
    Actor,
    Notification,
    Record,
    User,
    blocked,
    blocked_ids,
    check_version,
    fail,
    notify,
    now,
    page,
    public_user,
    utc,
)

from .models import ContactRequest, Conversation, FriendRequest, Message
from .relationships import ChangeStatus, lock_pair

router = APIRouter()


class SendText(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class ReadItems(BaseModel):
    ids: list[str] | None = None
    kind: str | None = None


def other_id(chat, uid):
    return chat.user_high if uid == chat.user_low else chat.user_low


def chat_for(db, cid, actor):
    chat = db.get(Conversation, cid)
    if not chat or actor.id not in (chat.user_low, chat.user_high):
        fail(404, "会话不存在")
    other = db.get(User, other_id(chat, actor.id))
    if not other or other.status != "active" or blocked(db, actor.id, other.id):
        fail(404, "会话已失效")
    return chat


def writable_chat(db, cid, actor):
    chat = chat_for(db, cid, actor)
    lock_pair(db, actor.id, other_id(chat, actor.id))
    db.refresh(chat, with_for_update=True)
    if chat.ended_at:
        fail(409, "会话已结束")
    return chat


class NotificationTarget(NamedTuple):
    path: str
    subject: str | None = None


def notification_target(db, actor, item) -> NotificationTarget | None:
    # Resolve the preview and link together, using the current grant even for old notifications.
    target = item.target_id
    kind = item.kind
    if kind == "relay":
        from app.modules.relays import badges

        shot = db.get(Record, target)
        if not shot or shot.author_id != item.actor_id:
            return None
        relay = badges(db, actor, [shot]).get(target)
        if relay:
            return NotificationTarget(f"/relays/{relay['id']}?photo={target}", relay["prompt"])
        return None
    if kind == "capsule":
        from app.modules.capsules import Capsule, inbox

        if db.scalar(inbox(actor.id).where(Capsule.id == target, Capsule.sender_id == item.actor_id)):
            return NotificationTarget(f"/me/capsules?letter={target}")
        return None
    if kind == "duet":
        from app.modules.atlas.access import visible
        from app.modules.atlas.models import Atlas, Duet

        duet = db.get(Duet, target)
        if not duet or duet.closed_at:
            return None
        album = db.get(Atlas, duet.atlas_id)
        if visible(db, album, actor) and album.status == "active":
            return NotificationTarget(f"/me/atlas?space={album.id}&view=duets&duet={duet.id}", duet.prompt)
        return None
    if kind == "atlas":
        from app.modules.atlas.access import visible
        from app.modules.atlas.models import Atlas
        if visible(db, db.get(Atlas, target), actor):
            return NotificationTarget("/me/atlas?space=" + target)
        return None
    if kind == "visit_admin" and actor.role == "admin":
        return NotificationTarget("/admin/visits")
    if kind == "visit":
        from app.modules.visits.models import Task
        task = db.get(Task, target)
        if task and actor.id in (task.requester_id, task.helper_id):
            return NotificationTarget("/visits/" + target, task.title)
        return None
    if kind in ("friend", "contact"):
        row = db.get(FriendRequest if kind == "friend" else ContactRequest, target)
        if not row or actor.id not in (row.sender_id, row.recipient_id):
            return None
        if row.status == "pending":
            return NotificationTarget("/inbox?tab=requests")
        if row.status != "accepted":
            return None
        if kind == "friend":
            return NotificationTarget(f"/users/{item.actor_id}")
        return NotificationTarget(f"/conversations/{row.conversation_id}")
    if kind == "message":
        chat = db.get(Conversation, target)
        if chat and actor.id in (chat.user_low, chat.user_high):
            return NotificationTarget(f"/conversations/{target}")
    if kind in ("record", "reaction", "record_like", "record_comment"):
        from app.modules.record_engagement import RecordComment
        from app.modules.records import can_read

        comment = db.get(RecordComment, target) if kind == "record_comment" else None
        row = db.get(Record, comment.record_id if comment else target)
        if not can_read(db, row, actor):
            return None
        if kind == "record_comment":
            if not comment or comment.status != "active" or comment.visibility != row.current_visibility:
                return None
            return NotificationTarget(f"/records/{row.id}#comments", row.body)
        if kind in ("reaction", "record_like") and not can_read(db, row, db.get(User, item.actor_id)):
            return None
        return NotificationTarget(f"/records/{row.id}", row.body)
    if kind in ("answer", "question"):
        from app.modules.places import Answer, Question, question_dict

        answer = db.get(Answer, target) if kind == "answer" else None
        question_id = answer.question_id if answer else target
        row = db.get(Question, question_id)
        data = question_dict(db, row, actor) if row else None
        if not data:
            return None
        if answer:
            if not any(value["id"] == answer.id for value in data["answers"]):
                return None
            if item.actor_id == row.asker_id and not answer.helpful_at:
                return None
            return NotificationTarget(f"/questions/{question_id}#answer-{answer.id}", row.body)
        return NotificationTarget(f"/questions/{question_id}", row.body)
    if kind in ("reply", "mate"):
        from app.modules.mates import MatePost, MateReply, mate_dict

        reply = db.get(MateReply, target) if kind == "reply" else None
        post_id = reply.post_id if reply else target
        row = db.get(MatePost, post_id)
        if not row or not mate_dict(db, row, actor):
            return None
        if reply:
            root = db.get(MateReply, reply.root_id) if reply.root_id else reply
            if reply.status != "active" or not root or root.status != "active":
                return None
            if db.get(User, root.author_id).status != "active" or blocked(db, actor.id, root.author_id):
                return None
            return NotificationTarget(f"/mates/{post_id}#reply-{root.id}", row.title or row.body)
        return NotificationTarget(f"/mates/{post_id}", row.title or row.body)
    return None


def notifications_for(db, actor, *, only_unread=False, kind=None):
    hidden = blocked_ids(db, actor)
    query = select(Notification).filter_by(recipient_id=actor.id)
    if only_unread:
        query = query.where(Notification.read_at.is_(None))
    if kind:
        query = query.where(Notification.kind == kind)
    for row in db.scalars(query.order_by(Notification.created_at.desc(), Notification.id.desc())):
        if row.actor_id in hidden:
            continue
        sender = db.get(User, row.actor_id) if row.actor_id else None
        if sender and sender.status != "active":
            continue
        target = notification_target(db, actor, row)
        if target:
            yield {
                "id": row.id,
                "kind": row.kind,
                "actor": public_user(sender) if sender else None,
                "target_id": row.target_id,
                "text": row.text,
                "path": target.path,
                "subject": target.subject[:64] if target.subject else None,
                "read_at": row.read_at,
                "created_at": utc(row.created_at),
            }


def unread_total(db, actor):
    return sum(1 for _ in notifications_for(db, actor, only_unread=True))


@router.get("/notifications")
def notifications(
    db: DB,
    actor: Actor,
    kind: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
    only_unread: bool = False,
):
    items = list(notifications_for(db, actor, kind=kind, only_unread=only_unread))
    return {**page(items, cursor, limit), "unread_count": sum(row["read_at"] is None for row in items)}


@router.put("/notifications/read")
def read_notifications(payload: ReadItems, db: DB, actor: Actor):
    changed = update(Notification).where(
        Notification.recipient_id == actor.id, Notification.read_at.is_(None)
    )
    if payload.ids is not None:
        changed = changed.where(Notification.id.in_(payload.ids))
    if payload.kind:
        changed = changed.where(Notification.kind == payload.kind)
    db.execute(changed.values(read_at=now()))
    return {"unread_count": unread_total(db, actor)}


def message_dict(row):
    return {
        "id": row.id,
        "sender_id": row.sender_id,
        "body": row.body,
        "created_at": utc(row.created_at),
        "read_at": row.read_at,
    }


def chat_info(db, chat, actor):
    other = db.get(User, other_id(chat, actor.id))
    latest = db.scalar(
        select(Message)
        .filter_by(conversation_id=chat.id, status="active")
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    unread = db.scalar(
        select(func.count(Message.id)).filter_by(
            conversation_id=chat.id, sender_id=other.id, read_at=None, status="active"
        )
    )
    return {
        "id": chat.id,
        "user": public_user(other),
        "status": "ended" if chat.ended_at else "active",
        "created_at": utc(chat.created_at),
        "version": chat.version,
        "unread_count": unread,
        "latest": message_dict(latest) if latest else None,
    }


@router.get("/conversations")
def conversations(db: DB, actor: Actor, cursor: str | None = None, limit: int = 20):
    rows = db.scalars(
        select(Conversation).where(or_(Conversation.user_low == actor.id, Conversation.user_high == actor.id))
    )
    hidden = blocked_ids(db, actor)
    result = []
    for chat in rows:
        other = db.get(User, other_id(chat, actor.id))
        if other and other.status == "active" and other.id not in hidden:
            result.append(chat_info(db, chat, actor))
    result.sort(key=lambda r: (r["latest"] or r)["created_at"], reverse=True)
    return page(result, cursor, limit)


@router.get("/conversations/{cid}/messages")
def chat_messages(cid: str, db: DB, actor: Actor, cursor: str | None = None, limit: int = 40):
    from .meal_plans import latest_plan

    chat = chat_for(db, cid, actor)
    query = select(Message).filter_by(conversation_id=cid, status="active")
    if cursor:
        last = db.get(Message, cursor)
        if not last or last.conversation_id != cid:
            fail(422, "消息游标无效")
        query = query.where(
            or_(
                Message.created_at < last.created_at,
                (Message.created_at == last.created_at) & (Message.id < last.id),
            )
        )
    limit = min(100, max(1, limit))
    rows = db.scalars(query.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1)).all()
    return {
        "conversation": chat_info(db, chat, actor),
        "meal": latest_plan(db, chat),
        "items": [message_dict(r) for r in reversed(rows[:limit])],
        "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
    }


@router.post("/conversations/{cid}/messages", status_code=201)
def send_message(cid: str, payload: SendText, db: DB, actor: Actor, request: Request):
    chat = writable_chat(db, cid, actor)
    other = other_id(chat, actor.id)
    if not payload.body.strip():
        fail(422, "请输入消息内容")
    key = request.headers.get("Idempotency-Key") or None
    if key:
        same = db.scalar(select(Message).filter_by(conversation_id=cid, sender_id=actor.id, request_key=key))
        if same:
            if same.status != "active" or same.body != payload.body.strip():
                fail(409, "消息已变化")
            return message_dict(same)
    row = Message(conversation_id=cid, sender_id=actor.id, body=payload.body.strip(), request_key=key)
    db.add(row)
    db.flush()
    notify(db, other, actor.id, "message", cid, "发来一条私信")
    return message_dict(row)


@router.put("/conversations/{cid}/read")
def read_conversation(cid: str, db: DB, actor: Actor, payload: ReadItems | None = None):
    chat = chat_for(db, cid, actor)
    mark = update(Message).where(
        Message.conversation_id == cid, Message.sender_id != actor.id, Message.read_at.is_(None)
    )
    if payload and payload.ids is not None:
        mark = mark.where(Message.id.in_(payload.ids))
    db.execute(mark.values(read_at=now()))
    info = chat_info(db, chat, actor)
    if not info["unread_count"]:
        db.execute(
            update(Notification)
            .filter_by(recipient_id=actor.id, kind="message", target_id=cid, read_at=None)
            .values(read_at=now())
        )
    return info


@router.put("/conversations/{cid}/status")
def close_chat(cid: str, payload: ChangeStatus, db: DB, actor: Actor, request: Request):
    chat = chat_for(db, cid, actor)
    if payload.status not in ("ended", "closed"):
        fail(422, "结束后需要重新申请联系")
    db.refresh(chat, with_for_update=True)
    if not chat.ended_at:
        check_version(chat, request)
        chat.ended_at = now()
        chat.pair_key = None
        db.flush()
    return chat_info(db, chat, actor)
