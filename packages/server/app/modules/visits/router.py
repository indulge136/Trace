from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import AwareDatetime
from sqlalchemy import or_, select

from app.core import DB, Actor, Viewer, check_version, fail, now, receipt, utc

from . import schemas as dto
from . import service as s
from .models import Account, Entry, Task
from .routing import plan
from .views import accessible, listing, role_for, view

router = APIRouter(tags=["帮我看看"])
ROOT = "/visits"
ADMIN = "/admin/visit-disputes"


def ticket(db, user, request, data):
    r = receipt(db, user, request, data.model_dump(mode="json") if data else {})
    if not r:
        fail(428, "请提供 Idempotency-Key")
    return r


def task(db, id, lock=False):
    t = db.get(Task, id, with_for_update=lock)
    if not t:
        fail(404, "未找到委托")
    return t


def admin_access(actor, t=None):
    if actor.role != "admin" or (t and role_for(t, actor) != "visitor"):
        fail(403, "需要非当事人的管理员权限")


@router.get(ROOT, response_model=dto.TaskPage, response_model_exclude_none=True)
def visits(
    db: DB,
    viewer: Viewer,
    scope: Literal["open", "posted", "taken"] = "open",
    place_id: str | None = None,
    q: str = "",
    at: AwareDatetime | None = None,
    limit: int = 20,
    cursor: str | None = None,
):
    return listing(db, viewer, scope, place_id, q, at, limit, cursor)


@router.post(
    ROOT + "/search", response_model=dto.TaskPage, response_model_exclude_none=True
)
def nearby(db: DB, viewer: Viewer, data: dto.Search):
    return listing(
        db,
        viewer,
        "open",
        data.place_id,
        data.q,
        data.at,
        data.limit,
        data.cursor,
        data,
    )


@router.post(
    ROOT + "/route", response_model=dto.RoutePage, response_model_exclude_none=True
)
def along_route(db: DB, viewer: Viewer, data: dto.RouteSearch):
    if not s.enabled():
        fail(403, "暂未开放路线推荐")
    route = plan(db, data)
    return {
        **listing(
            db,
            viewer,
            "open",
            None,
            data.q,
            data.at,
            data.limit,
            data.cursor,
            route=data,
            path=route["path"],
        ),
        **route,
    }


@router.get(ROOT + "/wallet")
def wallet(db: DB, actor: Actor):
    acc = db.scalar(select(Account).filter_by(user_id=actor.id))
    if not acc and not s.enabled():
        fail(403, "暂未开放")
    entries = db.scalars(
        select(Entry)
        .where(or_(Entry.owner_id == actor.id, Entry.recipient_id == actor.id))
        .order_by(Entry.created_at.desc())
        .limit(100)
    )
    return {
        "available": acc.available if acc else 100,
        "reserved": acc.reserved if acc else 0,
        "entries": [
            {
                "id": e.id,
                "task_id": e.task_id,
                "amount": e.amount,
                "kind": e.kind,
                "incoming": e.recipient_id == actor.id,
                "at": utc(e.created_at),
            }
            for e in entries
        ],
    }


@router.post(
    ROOT, status_code=201, response_model=dto.TaskView, response_model_exclude_none=True
)
def create(data: dto.Publish, db: DB, actor: Actor, request: Request):
    r = ticket(db, actor, request, data)
    t = task(db, r.resource_id) if r.resource_id else s.publish(db, actor, data)
    r.resource_id = t.id
    return view(db, t, actor)


@router.get(
    ROOT + "/{id}", response_model=dto.TaskView, response_model_exclude_none=True
)
def details(id: str, db: DB, viewer: Viewer):
    return view(db, task(db, id), viewer)


@router.get(ROOT + "/{id}/reward")
def reward(id: str, db: DB, actor: Actor):
    t = task(db, id)
    if role_for(t, actor) == "visitor":
        fail(404, "未找到奖励记录")
    return view(db, t, actor, False)["reward"]


def mutate(db, user, request, id, action, data=None):
    r = ticket(db, user, request, data)
    t = task(db, id, True)
    admin = action in ("assign", "resolve")
    role = role_for(t, user)
    if admin:
        admin_access(user, t)
    elif not accessible(db, t, user) and action != "claim":
        fail(404, "委托不可见")
    if r.resource_id:
        return view(db, t, user, admin=admin)
    stamp = now()
    if s.expire(db, t, stamp):
        db.commit()
        fail(409, "任务状态已变化，请刷新", "EXPIRED")
    if not request.headers.get("if-match"):
        fail(428, "请提供 If-Match")
    check_version(t, request)
    if role == "visitor" and not admin and action != "claim":
        fail(403, "无权操作")
    if action in ("review", "cancel", "decision", "thanks", "withdraw-thanks") and role != "owner":
        fail(403, "仅发布人可操作")
    if action in ("draft", "reports", "release", "check-in") and role != "helper":
        fail(403, "仅接单人可操作")
    if not admin and s.unsafe(db, t):
        fail(403, "访问受限")
    if action == "claim":
        if not accessible(db, t, user):
            fail(409, "该需求不可接")
        s.take(db, t, user.id, data, stamp)
    elif action == "cancel":
        if t.status != "open":
            fail(409, "接单后无法直接撤销")
        s.finish(db, t, "cancelled", user.id)
    elif action == "release":
        if t.status == "claimed":
            s.abandon(db, t, stamp, user.id)
        elif t.status == "observing":
            s.finish(db, t, "expired", user.id)
        else:
            fail(409, "该委托当前不可释放")
    elif action == "check-in":
        s.check_in(db, t, user.id, data, stamp)
    elif action in ("reports", "draft"):
        s.deliver(db, t, user.id, data, stamp, action == "draft")
    elif action == "review":
        s.review(db, t, user.id, data, stamp)
    elif action == "thanks":
        s.send_thanks(db, t, data.body, stamp)
    elif action == "withdraw-thanks":
        s.withdraw_thanks(db, t)
    elif action == "decision":
        if t.status not in ("submitted", "accepted", "revision") or not set(
            data.checks
        ) <= {q["id"] for q in t.questions}:
            fail(409, "请先查看交付报告")
        first = t.decision.get("first_at", stamp.isoformat())
        # A later trip update must not rewrite the closed decision cohort.
        window_choice = t.decision.get("window_choice")
        if stamp <= utc(t.due_at) + timedelta(hours=48):
            window_choice = data.choice
        t.decision = {
            "window_choice": window_choice,
            "max_wait_minutes": t.decision.get("max_wait_minutes"),
            **data.model_dump(),
            "first_at": first,
            "updated_at": stamp.isoformat(),
        }
        s.event(db, t, user.id, "decision")
    elif action == "disputes":
        if t.status not in s.ACTIVE:
            fail(409, "当前不能发起争议")
        s.dispute(db, t, data.reason, stamp, user.id)
    elif admin:
        case = s.case_of(db, t)
        if t.status != "disputed" or not case:
            fail(409, "争议已处理")
        if action == "assign":
            if case.assigned_to:
                fail(409, "已有经办人")
            case.assigned_to = user.id
            s.event(db, t, user.id, "assign")
        else:
            if case.assigned_to != user.id:
                fail(403, "仅经办人可裁决")
            case.verdict = data.verdict
            case.explanation = data.reason
            s.finish(
                db, t, "accepted" if data.verdict == "accept" else "rejected", user.id
            )
    r.resource_id = t.id
    db.flush()
    return view(db, t, user, admin=admin)


@router.get(ADMIN)
def cases(db: DB, actor: Actor):
    admin_access(actor)
    tasks = db.scalars(
        select(Task).where(Task.status == "disputed").order_by(Task.updated_at)
    )
    return {
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "version": t.version,
                "deadline": utc(t.next_action_at) if t.next_action_at else None,
                "assigned": s.case_of(db, t).assigned_to == actor.id,
                "taken": bool(s.case_of(db, t).assigned_to),
            }
            for t in tasks
            if role_for(t, actor) == "visitor"
        ]
    }


@router.get(
    ADMIN + "/{id}", response_model=dto.TaskView, response_model_exclude_none=True
)
def inspect_case(id: str, db: DB, actor: Actor):
    t = task(db, id)
    admin_access(actor, t)
    case = s.case_of(db, t)
    if not case or case.assigned_to != actor.id or t.status != "disputed":
        fail(403, "请先领取争议")
    s.event(db, t, actor.id, "read_evidence")
    return view(db, t, actor, admin=True)


@router.post(
    ROOT + "/{id}/claim", response_model=dto.TaskView, response_model_exclude_none=True
)
def visit_claim(id: str, db: DB, actor: Actor, request: Request, data: dto.ClaimInput):
    return mutate(db, actor, request, id, "claim", data)


@router.post(
    ROOT + "/{id}/check-in",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_check_in(id: str, db: DB, actor: Actor, request: Request, data: dto.CheckIn):
    return mutate(db, actor, request, id, "check-in", data)


@router.post(
    ROOT + "/{id}/release",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_release(id: str, db: DB, actor: Actor, request: Request):
    return mutate(db, actor, request, id, "release")


@router.post(
    ROOT + "/{id}/cancel", response_model=dto.TaskView, response_model_exclude_none=True
)
def visit_cancel(id: str, db: DB, actor: Actor, request: Request):
    return mutate(db, actor, request, id, "cancel")


@router.put(
    ROOT + "/{id}/draft", response_model=dto.TaskView, response_model_exclude_none=True
)
def visit_draft(id: str, db: DB, actor: Actor, request: Request, data: dto.Delivery):
    return mutate(db, actor, request, id, "draft", data)


@router.post(
    ROOT + "/{id}/reports",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_reports(id: str, db: DB, actor: Actor, request: Request, data: dto.Delivery):
    return mutate(db, actor, request, id, "reports", data)


@router.post(
    ROOT + "/{id}/review", response_model=dto.TaskView, response_model_exclude_none=True
)
def visit_review(id: str, db: DB, actor: Actor, request: Request, data: dto.Review):
    return mutate(db, actor, request, id, "review", data)


@router.post(
    ROOT + "/{id}/thanks", response_model=dto.TaskView, response_model_exclude_none=True
)
def visit_thanks(id: str, db: DB, actor: Actor, request: Request, data: dto.Thanks):
    return mutate(db, actor, request, id, "thanks", data)


@router.post(
    ROOT + "/{id}/withdraw-thanks",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def withdraw_visit_thanks(id: str, db: DB, actor: Actor, request: Request):
    return mutate(db, actor, request, id, "withdraw-thanks")


@router.post(
    ROOT + "/{id}/disputes",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_disputes(id: str, db: DB, actor: Actor, request: Request, data: dto.Reason):
    return mutate(db, actor, request, id, "disputes", data)


@router.put(
    ROOT + "/{id}/decision",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_decision(id: str, db: DB, actor: Actor, request: Request, data: dto.Decision):
    return mutate(db, actor, request, id, "decision", data)


@router.post(
    ADMIN + "/{id}/assign",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_assign(id: str, db: DB, actor: Actor, request: Request):
    return mutate(db, actor, request, id, "assign")


@router.post(
    ADMIN + "/{id}/resolve",
    response_model=dto.TaskView,
    response_model_exclude_none=True,
)
def visit_resolve(id: str, db: DB, actor: Actor, request: Request, data: dto.Verdict):
    return mutate(db, actor, request, id, "resolve", data)
