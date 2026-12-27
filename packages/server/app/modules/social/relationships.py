import hashlib
import os
import secrets
from datetime import timedelta

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select

from app.core import (
    DB,
    Actor,
    Block,
    Friendship,
    Notification,
    User,
    blocked,
    blocked_ids,
    check_version,
    fail,
    get_user,
    is_friend,
    notify,
    now,
    page,
    public_user,
    receipt,
    utc,
)

from .models import (
    ContactRequest,
    Conversation,
    FriendRequest,
    Group,
    GroupMember,
    Invite,
)

router = APIRouter()


class RequestInput(BaseModel):
    target_user_id: str
    note: str = Field("", max_length=120)
    post_id: str | None = None


class ChangeStatus(BaseModel):
    status: str


class GroupInput(BaseModel):
    name: str = Field(max_length=40)
    member_ids: list[str] | None = None


class MembersInput(BaseModel):
    member_ids: list[str]


class Redeem(BaseModel):
    token: str = Field(min_length=8, max_length=160)


def pair_key(a, b):
    return ":".join(sorted((a, b)))


def lock_pair(db, a, b):
    if a == b:
        fail(422, "请选择其他用户")
    users = db.scalars(select(User).where(User.id.in_([a, b])).order_by(User.id).with_for_update()).all()
    if len(users) != 2 or any(u.status != "active" for u in users) or blocked(db, a, b):
        fail(404, "用户暂时不可用")
    return next(u for u in users if u.id == b)


def friend_list(db, uid):
    pairs = db.scalars(select(Friendship).where(or_(Friendship.user_low == uid, Friendship.user_high == uid)))
    ids = [p.user_low if p.user_high == uid else p.user_high for p in pairs]
    return list(
        db.scalars(
            select(User).where(User.id.in_(ids), User.status == "active").order_by(User.display_name, User.id)
        )
    )


def cleanup_friends(db, a, b):
    from app.modules.atlas.access import close_pair
    from app.modules.capsules import revoke_pair as revoke_letters
    from app.modules.records import revoke_pair

    close_pair(db, a, b)
    revoke_letters(db, a, b)
    low, high = sorted([a, b])
    db.execute(delete(Friendship).where(Friendship.user_low == low, Friendship.user_high == high))
    for owner, member in [(a, b), (b, a)]:
        groups = db.scalars(
            select(Group)
            .join(GroupMember, Group.id == GroupMember.group_id)
            .where(Group.owner_id == owner, GroupMember.user_id == member)
            .with_for_update()
        ).all()
        for group in groups:
            group.version += 1
        db.execute(
            delete(GroupMember).where(
                GroupMember.group_id.in_([g.id for g in groups]), GroupMember.user_id == member
            )
        )
        user = db.get(User, owner)
        defaults = user.settings.get("default_recipient_ids", [])
        if member in defaults:
            user.settings = {**user.settings, "default_recipient_ids": [m for m in defaults if m != member]}
            user.version += 1
    revoke_pair(db, a, b)
    db.execute(
        delete(Notification).where(
            Notification.recipient_id.in_([a, b]),
            Notification.actor_id.in_([a, b]),
            Notification.kind.in_(["record", "reaction", "friend", "capsule"]),
        )
    )


def end_connections(db, a, b):
    cleanup_friends(db, a, b)
    key = pair_key(a, b)
    for model in (FriendRequest, ContactRequest):
        pending = db.scalar(select(model).where(model.pair_key == key))
        if pending:
            pending.status = "cancelled"
            pending.pair_key = None
            pending.version += 1
    chat = db.scalar(select(Conversation).where(Conversation.pair_key == key))
    if chat:
        chat.pair_key = None
        chat.ended_at = now()
        chat.version += 1
    db.execute(
        delete(Notification).where(Notification.recipient_id.in_([a, b]), Notification.actor_id.in_([a, b]))
    )


def relation(db, actor, uid):
    if not actor or actor.id == uid:
        return {}
    key = pair_key(actor.id, uid)
    chat = db.scalar(select(Conversation).where(Conversation.pair_key == key))
    info = {"is_friend": is_friend(db, actor.id, uid), "conversation_id": chat.id if chat else None}
    for kind, model in [("friend", FriendRequest), ("contact", ContactRequest)]:
        pending = db.scalar(select(model).where(model.pair_key == key))
        if pending:
            info[kind + "_request"] = {
                "id": pending.id,
                "incoming": pending.recipient_id == actor.id,
                "version": pending.version,
            }
    return info


@router.get("/friends")
def friends(db: DB, actor: Actor, q: str = "", cursor: str | None = None, limit: int = 100):
    needle = q.strip().casefold()
    users = [
        public_user(u) for u in friend_list(db, actor.id) if needle in (u.handle + u.display_name).casefold()
    ]
    return page(users, cursor, limit)


@router.delete("/friends/{user_id}", status_code=204)
def unfriend(user_id: str, db: DB, actor: Actor):
    lock_pair(db, actor.id, user_id)
    if is_friend(db, actor.id, user_id):
        cleanup_friends(db, actor.id, user_id)


@router.get("/blocks")
def block_list(db: DB, actor: Actor):
    ids = select(Block.blocked_id).where(Block.blocker_id == actor.id)
    users = db.scalars(select(User).where(User.id.in_(ids), User.status == "active"))
    return {"items": [{"id": u.id, "display_name": u.display_name} for u in users]}


@router.put("/blocks/{user_id}")
def block(user_id: str, db: DB, actor: Actor):
    if actor.id == user_id:
        fail(422, "无法屏蔽自己")
    get_user(db, user_id)
    db.scalars(select(User).where(User.id.in_([actor.id, user_id])).order_by(User.id).with_for_update()).all()
    if not db.scalar(select(Block).filter_by(blocker_id=actor.id, blocked_id=user_id)):
        from app.modules.relays import disconnect

        end_connections(db, actor.id, user_id)
        disconnect(db, actor.id, user_id)
        db.add(Block(blocker_id=actor.id, blocked_id=user_id))
    return {"blocked": True}


@router.delete("/blocks/{user_id}", status_code=204)
def unblock(user_id: str, db: DB, actor: Actor):
    db.execute(delete(Block).where(Block.blocker_id == actor.id, Block.blocked_id == user_id))


def request_dict(db, row, uid):
    other = row.sender_id if uid == row.recipient_id else row.recipient_id
    result = {
        "id": row.id,
        "status": row.status,
        "incoming": uid == row.recipient_id,
        "user": public_user(get_user(db, other)),
        "note": row.note,
        "created_at": row.created_at,
        "version": row.version,
    }
    if isinstance(row, ContactRequest):
        result["conversation_id"] = row.conversation_id
        if row.post_id:
            from app.modules.mates import MatePost, mate_dict

            post = db.get(MatePost, row.post_id)
            if post and mate_dict(db, post, db.get(User, uid)):
                result["post_id"] = row.post_id
    return result


def requests_for(model, db, actor, cursor, limit):
    hidden = blocked_ids(db, actor)
    active = select(User.id).where(User.status == "active")
    rows = db.scalars(
        select(model)
        .where(
            model.status == "pending",
            model.sender_id.in_(active),
            model.recipient_id.in_(active),
            or_(model.recipient_id == actor.id, model.sender_id == actor.id),
        )
        .order_by(model.created_at.desc(), model.id.desc())
    )
    items = [
        request_dict(db, row, actor.id)
        for row in rows
        if row.sender_id not in hidden and row.recipient_id not in hidden
    ]
    return page(items, cursor, limit)


@router.get("/friend-requests")
def friend_requests(db: DB, actor: Actor, cursor: str | None = None, limit: int = 20):
    return requests_for(FriendRequest, db, actor, cursor, limit)


@router.get("/contact-requests")
def contact_requests(db: DB, actor: Actor, cursor: str | None = None, limit: int = 20):
    return requests_for(ContactRequest, db, actor, cursor, limit)


def create_request(db, actor, payload, model, request=None):
    ticket = receipt(db, actor, request, payload.model_dump()) if request else None
    target = lock_pair(db, actor.id, payload.target_user_id)
    if ticket and ticket.resource_id:
        previous = db.get(model, ticket.resource_id)
        if previous:
            return request_dict(db, previous, actor.id)
    key = pair_key(actor.id, target.id)
    existing = db.scalar(select(model).where(model.pair_key == key))
    if existing:
        if ticket:
            ticket.resource_id = existing.id
        return request_dict(db, existing, actor.id)
    friends = is_friend(db, actor.id, target.id)
    if model is FriendRequest and friends:
        fail(409, "你们已经是好友")
    row = model(sender_id=actor.id, recipient_id=target.id, note=payload.note.strip(), pair_key=key)
    kind, text = "friend", "请求添加你为好友"
    if model is ContactRequest:
        kind, text = "contact", "想和你私下聊聊"
        if not friends and not target.settings.get("allow_stranger_contact", True):
            fail(403, "对方仅接受好友的联系申请")
        if db.scalar(select(Conversation).where(Conversation.pair_key == key)):
            fail(409, "你们已经可以聊天了")
        cooldown = int(os.getenv("TRACE_CONTACT_COOLDOWN_HOURS", "24"))
        recent = select(ContactRequest).filter_by(
            sender_id=actor.id, recipient_id=target.id, status="declined"
        )
        if db.scalar(recent.where(ContactRequest.updated_at >= now() - timedelta(hours=cooldown))):
            fail(409, "对方近期已婉拒，请稍后再试")
        if payload.post_id:
            from app.modules.mates import MatePost, mate_dict

            post = db.get(MatePost, payload.post_id)
            if not post or not mate_dict(db, post, actor) or not mate_dict(db, post, target):
                fail(404, "来源帖子暂时无法查看")
            row.post_id = post.id
    db.add(row)
    db.flush()
    if ticket:
        ticket.resource_id = row.id
    notify(db, target.id, actor.id, kind, row.id, text)
    return request_dict(db, row, actor.id)


@router.post("/friend-requests", status_code=201)
def request_friend(payload: RequestInput, db: DB, actor: Actor, request: Request):
    return create_request(db, actor, payload, FriendRequest, request)


@router.post("/contact-requests", status_code=201)
def request_contact(payload: RequestInput, db: DB, actor: Actor, request: Request):
    return create_request(db, actor, payload, ContactRequest, request)


def update_request(model, rid, status, request, db, actor):
    row = db.get(model, rid)
    if not row or actor.id not in (row.sender_id, row.recipient_id):
        fail(404, "申请已失效")
    incoming = row.recipient_id == actor.id
    if (incoming and status not in ("accepted", "declined")) or (not incoming and status != "cancelled"):
        fail(403, "无法执行该操作")
    other = row.sender_id if incoming else row.recipient_id
    lock_pair(db, actor.id, other)
    db.refresh(row, with_for_update=True)
    if row.status == status:
        return request_dict(db, row, actor.id)
    if row.status != "pending":
        fail(409, "该申请已处理")
    check_version(row, request)
    row.status = status
    key = row.pair_key
    row.pair_key = None
    kind = "friend" if model is FriendRequest else "contact"
    db.execute(delete(Notification).where(Notification.kind == kind, Notification.target_id == rid))
    if status == "accepted":
        low, high = sorted([actor.id, other])
        if model is FriendRequest:
            db.add(Friendship(user_low=low, user_high=high))
            text = "通过了你的好友申请"
        else:
            chat = Conversation(user_low=low, user_high=high, pair_key=key)
            db.add(chat)
            db.flush()
            row.conversation_id = chat.id
            text = "同意了你的联系请求"
        notify(db, other, actor.id, kind, rid, text)
    db.flush()
    return request_dict(db, row, actor.id)


@router.put("/friend-requests/{rid}/status")
def friend_status(rid: str, payload: ChangeStatus, request: Request, db: DB, actor: Actor):
    return update_request(FriendRequest, rid, payload.status, request, db, actor)


@router.put("/contact-requests/{rid}/status")
def contact_status(rid: str, payload: ChangeStatus, request: Request, db: DB, actor: Actor):
    return update_request(ContactRequest, rid, payload.status, request, db, actor)


@router.post("/invites", status_code=201)
def invite(db: DB, actor: Actor):
    token = secrets.token_urlsafe(32)
    expiry = now() + timedelta(days=7)
    db.add(
        Invite(inviter_id=actor.id, token_hash=hashlib.sha256(token.encode()).hexdigest(), expires_at=expiry)
    )
    return {"token": token, "expires_at": expiry}


@router.post("/invites/redeem")
def redeem(payload: Redeem, db: DB, actor: Actor):
    digest = hashlib.sha256(payload.token.encode()).hexdigest()
    invitation = db.scalar(select(Invite).where(Invite.token_hash == digest).with_for_update())
    if not invitation or invitation.used_at or utc(invitation.expires_at) <= now():
        fail(409, "邀请已使用或已过期")
    result = create_request(db, actor, RequestInput(target_user_id=invitation.inviter_id), FriendRequest)
    invitation.used_at = now()
    return result


def group_dict(db, group):
    members = db.scalars(
        select(GroupMember.user_id)
        .join(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group.id, User.status == "active")
    ).all()
    return {"id": group.id, "name": group.name, "member_ids": list(members), "version": group.version}


def own_group(db, actor, group_id, request):
    db.scalar(select(User.id).where(User.id == actor.id).with_for_update())
    group = db.scalar(select(Group).filter_by(id=group_id, owner_id=actor.id).with_for_update())
    if not group:
        fail(404, "分组不存在")
    check_version(group, request)
    return group


def set_group(db, actor, group, name, member_ids):
    name = name.strip()
    if not name:
        fail(422, "请填写分组名称")
    other = select(Group).filter_by(owner_id=actor.id, name=name).where(Group.id != group.id)
    if db.scalar(other):
        fail(409, "已有同名分组")
    group.name = name
    if not group.id:
        db.add(group)
        db.flush()
    if member_ids is not None:
        members = set(member_ids)
        if not members.issubset({u.id for u in friend_list(db, actor.id)}):
            fail(409, "好友关系已变化，请重新选择")
        db.execute(delete(GroupMember).where(GroupMember.group_id == group.id))
        db.add_all(GroupMember(group_id=group.id, user_id=uid) for uid in members)
    db.flush()
    return group_dict(db, group)


@router.get("/groups")
def groups(db: DB, actor: Actor, cursor: str | None = None, limit: int = 100):
    rows = db.scalars(select(Group).filter_by(owner_id=actor.id).order_by(Group.name))
    return page([group_dict(db, g) for g in rows], cursor, limit)


@router.post("/groups", status_code=201)
def create_group(payload: GroupInput, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, payload.model_dump())
    db.scalar(select(User.id).where(User.id == actor.id).with_for_update())
    if ticket and ticket.resource_id:
        group = db.get(Group, ticket.resource_id)
        if not group:
            fail(404, "分组已删除")
        return group_dict(db, group)
    result = set_group(db, actor, Group(owner_id=actor.id), payload.name, payload.member_ids)
    if ticket:
        ticket.resource_id = result["id"]
    return result


@router.patch("/groups/{group_id}")
def edit_group(group_id: str, payload: GroupInput, db: DB, actor: Actor, request: Request):
    return set_group(db, actor, own_group(db, actor, group_id, request), payload.name, payload.member_ids)


@router.put("/groups/{group_id}/members")
def group_members(group_id: str, payload: MembersInput, db: DB, actor: Actor, request: Request):
    group = own_group(db, actor, group_id, request)
    return set_group(db, actor, group, group.name, payload.member_ids)


@router.delete("/groups/{group_id}", status_code=204)
def remove_group(group_id: str, db: DB, actor: Actor, request: Request):
    db.delete(own_group(db, actor, group_id, request))
