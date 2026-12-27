"""Two participants can agree on one upcoming meal inside an open conversation."""

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, Field, field_validator
from sqlalchemy import select

from app.core import DB, Actor, check_version, fail, notify, now, receipt, utc
from app.modules.mates.models import MatePost
from app.modules.mates.schedule import occurrences
from app.modules.mates.schemas import Input, MealType
from app.modules.mates.service import (
    actual_status,
    authorized_post,
    deadline,
    public_location,
    windows_adapter,
)

from .messaging import chat_for, other_id, writable_chat
from .models import ContactRequest, MealPlan, Message

router = APIRouter(prefix="/conversations/{cid}")


class MealProposal(Input):
    meal_type: MealType
    starts_at: AwareDatetime
    venue: str = Field(min_length=1, max_length=80)
    place_id: str | None = None
    note: str = Field(default="", max_length=100)

    @field_validator("meal_type")
    @classmethod
    def specific_meal(cls, value):
        if value == "不限餐次":
            raise ValueError("请选择餐次")
        return value


class MealDecision(Input):
    status: Literal["accepted", "declined", "cancelled"]


class MealDetails(MealProposal):
    id: str
    sender_id: str
    version: int
    status: Literal["pending", "accepted", "declined", "cancelled", "expired", "elapsed"]


class MealDraft(Input):
    post_id: str
    version: int
    meal_type: MealType
    starts_at: datetime | None
    venue: str
    place_id: str | None


def details(db, chat, message, plan):
    state = plan.status
    if state in ("pending", "accepted"):
        if utc(plan.starts_at) <= now():
            state = "expired" if state == "pending" else "elapsed"
        elif chat.ended_at:
            state = "cancelled"
    place = public_location(db, plan.place_id)
    return MealDetails(
        id=plan.id, sender_id=message.sender_id, version=plan.version, status=state,
        meal_type=plan.meal_type, starts_at=utc(plan.starts_at), venue=plan.venue,
        place_id=place.id if place else None, note=plan.note,
    )


def latest_plan(db, chat):
    pair = db.execute(
        select(Message, MealPlan)
        .join(MealPlan, Message.id == MealPlan.id)
        .where(Message.conversation_id == chat.id, Message.status == "active")
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    ).first()
    return details(db, chat, *pair) if pair else None


@router.get("/meal-draft")
def meal_draft(cid: str, db: DB, actor: Actor, post_id: str | None = None) -> MealDraft | None:
    chat = chat_for(db, cid, actor)
    if chat.ended_at:
        return None
    if not post_id:
        post_id = db.scalar(select(ContactRequest.post_id).filter_by(conversation_id=cid, status="accepted"))
    post = db.get(MatePost, post_id) if post_id else None
    if not post or not post.meal_type or post.author_id not in (chat.user_low, chat.user_high):
        return None
    instant = now()
    if not authorized_post(db, post, actor) or actual_status(post, instant) != "open":
        return None
    place = public_location(db, post.node_id)
    starts = []
    for window in windows_adapter.validate_python(post.windows):
        for start, _ in occurrences(window, instant, deadline(post)):
            if start > instant:
                starts.append(start)
                break
    return MealDraft(
        post_id=post.id, version=post.version, meal_type=post.meal_type,
        starts_at=min(starts, default=None), venue=place.name if place else "", place_id=place.id if place else None,
    )


def invitation_text(payload: MealProposal, zone: str) -> str:
    local = payload.starts_at.astimezone(ZoneInfo(zone))
    note = f" · {payload.note}" if payload.note else ""
    return f"约你吃{payload.meal_type} · {local:%Y-%m-%d %H:%M %z} · {payload.venue}{note}"


@router.post("/meals", status_code=201)
def propose(cid: str, payload: MealProposal, db: DB, actor: Actor, request: Request) -> MealDetails:
    chat = writable_chat(db, cid, actor)
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        message = db.get(Message, ticket.resource_id)
        if not message or message.status != "active":
            fail(404, "这张约饭卡已失效")
        return details(db, chat, message, db.get(MealPlan, message.id))
    if payload.starts_at <= now():
        fail(422, "请选择未来的见面时间")
    if payload.place_id:
        place = public_location(db, payload.place_id)
        if not place or place.name != payload.venue:
            fail(422, "请重新选择见面地点")
    previous = latest_plan(db, chat)
    if previous and previous.status in ("pending", "accepted"):
        fail(409, "你们已有一张进行中的约饭卡")
    message = Message(conversation_id=cid, sender_id=actor.id, body=invitation_text(payload, actor.timezone))
    db.add(message)
    db.flush()
    plan = MealPlan(id=message.id, **payload.model_dump(exclude={"starts_at"}), starts_at=utc(payload.starts_at))
    db.add(plan)
    if ticket:
        ticket.resource_id = message.id
    db.flush()
    notify(db, other_id(chat, actor.id), actor.id, "message", cid, "发来一张约饭卡")
    return details(db, chat, message, plan)


@router.put("/meals/{mid}")
def decide(cid: str, mid: str, payload: MealDecision, db: DB, actor: Actor, request: Request) -> MealDetails:
    chat = writable_chat(db, cid, actor)
    message = db.get(Message, mid)
    if not message or message.conversation_id != cid or message.status != "active":
        fail(404, "找不到这张约饭卡")
    plan = db.get(MealPlan, mid, with_for_update=True)
    if not plan:
        fail(404, "找不到这张约饭卡")
    mine = actor.id == message.sender_id
    if payload.status in ("accepted", "declined") and mine:
        fail(403, "约饭卡需要由对方回应")
    if plan.status == payload.status:
        return details(db, chat, message, plan)
    if plan.status == "pending" and not mine and payload.status == "cancelled":
        fail(403, "仅发起人可以撤回邀请")
    if utc(plan.starts_at) <= now():
        fail(409, "见面时间已过，可以另约时间")
    if plan.status != "pending" and not (plan.status == "accepted" and payload.status == "cancelled"):
        fail(409, "这张约饭卡已处理")
    check_version(plan, request)
    text = {
        "accepted": "已确认饭约，到时见！",
        "declined": "这次不太方便，先不约啦。",
        "cancelled": "已撤回约饭邀请" if plan.status == "pending" else "已取消这次饭约",
    }[payload.status]
    plan.status = payload.status
    db.add(Message(conversation_id=cid, sender_id=actor.id, body=text))
    notify(db, other_id(chat, actor.id), actor.id, "message", cid, text)
    db.flush()
    return details(db, chat, message, plan)
