from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core import (
    DB,
    Actor,
    Favorite,
    Place,
    Record,
    SessionToken,
    Subscription,
    User,
    blocked,
    check_version,
    fail,
    get_place,
    page,
    place_dict,
    receipt,
    utc,
)
from app.modules.record_engagement import (
    RecordComment,
    accessible_record,
    engagement_map,
)

from .models import Message, ModerationAction, Report

router = APIRouter()


class ReportInput(BaseModel):
    kind: str
    target_id: str
    reason: str = Field(min_length=1, max_length=500)


class Decision(BaseModel):
    action: str
    reason: str = Field(min_length=1, max_length=500)


def visible_target(db, kind, target_id, viewer):
    if kind == "place":
        row = db.get(Place, target_id)
        if row and row.status == "active" and row.scope == "public":
            return place_dict(row)
    elif kind == "record":
        from app.modules.records import record_dict

        row = db.get(Record, target_id)
        if row and row.current_visibility == "public":
            return record_dict(db, row, viewer, public=True)
    elif kind == "question":
        from app.modules.places import Question, question_dict

        row = db.get(Question, target_id)
        if row:
            return question_dict(db, row, viewer)
    elif kind == "mate":
        from app.modules.mates import MatePost, mate_dict

        row = db.get(MatePost, target_id)
        if row:
            return mate_dict(db, row, viewer)
    return None


@router.get("/favorites")
def favorites(
    db: DB,
    actor: Actor,
    kind: str | None = None,
    target_id: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
):
    from app.modules.records import public_cards, record_dict

    q = select(Favorite).filter_by(user_id=actor.id)
    if kind:
        q = q.where(Favorite.kind == kind)
    if target_id:
        q = q.where(Favorite.target_id == target_id)
    rows = db.scalars(q.order_by(Favorite.created_at.desc(), Favorite.id.desc())).all()
    result = page(rows, cursor, limit)
    target_ids = [row.target_id for row in result["items"] if row.kind == "record"]
    cards = {}
    if target_ids:
        records = db.scalars(select(Record).where(Record.id.in_(target_ids))).all()
        cards = {row.id: card for row, card in public_cards(db, records, actor)}
        for record in records:
            if record.current_visibility != "public":
                cards[record.id] = record_dict(db, record, actor)
    result["items"] = [
        {
            "id": row.id,
            "kind": row.kind,
            "target_id": row.target_id,
            "created_at": utc(row.created_at),
            "target": cards.get(row.target_id)
            if row.kind == "record"
            else visible_target(db, row.kind, row.target_id, actor),
        }
        for row in result["items"]
    ]
    return result


@router.put("/favorites/{kind}/{target_id}")
def save(kind: str, target_id: str, db: DB, actor: Actor):
    if kind == "record":
        accessible_record(db, target_id, actor, lock=True)
    elif not visible_target(db, kind, target_id, actor):
        fail(404, "内容暂时无法收藏")
    values = {"kind": kind, "target_id": target_id, "user_id": actor.id}
    if not db.scalar(select(Favorite.id).filter_by(**values)):
        db.add(Favorite(**values))
    if kind == "record":
        return {"saved": True, **engagement_map(db, [target_id], actor)[target_id]}
    return {"saved": True}


@router.delete("/favorites/{kind}/{target_id}", responses={204: {"description": "收藏已移除"}})
def unsave(kind: str, target_id: str, db: DB, actor: Actor):
    from app.modules.records import can_read

    record = db.get(Record, target_id, with_for_update=True) if kind == "record" else None
    db.execute(delete(Favorite).filter_by(kind=kind, target_id=target_id, user_id=actor.id))
    if record and can_read(db, record, actor):
        return {"saved": False, **engagement_map(db, [target_id], actor)[target_id]}
    return Response(status_code=204)


@router.get("/subscriptions")
def subscriptions(
    db: DB, actor: Actor, node_id: str | None = None, cursor: str | None = None, limit: int = 20
):
    q = select(Subscription).filter_by(user_id=actor.id)
    if node_id:
        q = q.where(Subscription.node_id == node_id)
    items = [
        {
            "node_id": row.node_id,
            "node": visible_target(db, "place", row.node_id, actor),
            "created_at": utc(row.created_at),
        }
        for row in db.scalars(q.order_by(Subscription.created_at.desc()))
    ]
    return page(items, cursor, limit)


@router.put("/subscriptions/places/{node_id}")
def subscribe(node_id: str, db: DB, actor: Actor):
    place = get_place(db, node_id)
    if not db.scalar(select(Subscription.id).filter_by(user_id=actor.id, node_id=place.id)):
        db.add(Subscription(user_id=actor.id, node_id=place.id))
    return {"subscribed": True}


@router.delete("/subscriptions/places/{node_id}", status_code=204)
def unsubscribe(node_id: str, db: DB, actor: Actor):
    db.execute(delete(Subscription).filter_by(user_id=actor.id, node_id=node_id))


def report_target(db, kind, target_id):
    from app.modules.mates import MatePost, MateReply
    from app.modules.places import Answer, Question

    models = {
        "user": User,
        "record": Record,
        "record_comment": RecordComment,
        "place": Place,
        "question": Question,
        "answer": Answer,
        "mate": MatePost,
        "mate_reply": MateReply,
        "message": Message,
    }
    if kind not in models:
        fail(422, "不支持该举报类型")
    row = db.get(models[kind], target_id)
    if not row or row.status in ("deleted", "merged"):
        return None
    if kind == "record" and row.current_visibility != "public":
        return None
    if kind == "record_comment":
        parent = db.get(Record, row.record_id)
        if (
            row.visibility != "public"
            or not parent
            or parent.current_visibility != "public"
            or parent.status != "active"
        ):
            return None
    if kind == "place" and row.scope != "public":
        return None
    return row


def may_report(db, actor, kind, row):
    if not row or row.status != "active":
        return False
    if kind == "user":
        return row.id != actor.id and not blocked(db, actor.id, row.id)
    if kind == "record_comment":
        from app.modules.records import can_read

        parent = db.get(Record, row.record_id)
        return (
            actor.id != row.author_id
            and can_read(db, parent, actor, public=True)
            and db.get(User, row.author_id).status == "active"
            and not blocked(db, actor.id, row.author_id)
            and not blocked(db, parent.author_id, row.author_id)
        )
    if kind == "message":
        from .messaging import chat_for

        chat_for(db, row.conversation_id, actor)
        return row.sender_id != actor.id
    if kind == "answer":
        q = visible_target(db, "question", row.question_id, actor)
        return q and any(answer["id"] == row.id for answer in q["answers"])
    if kind == "mate_reply":
        from app.modules.mates import MateReply

        root = db.get(MateReply, row.root_id) if row.root_id else row
        return (
            root
            and root.status == "active"
            and not blocked(db, actor.id, row.author_id)
            and not blocked(db, actor.id, root.author_id)
            and visible_target(db, "mate", row.post_id, actor)
        )
    return visible_target(db, kind, row.id, actor)


@router.post("/reports", status_code=201)
def report(payload: ReportInput, db: DB, actor: Actor, request: Request):
    if not payload.reason.strip():
        fail(422, "请填写原因")
    row = report_target(db, payload.kind, payload.target_id)
    if not may_report(db, actor, payload.kind, row):
        fail(404, "该内容不可用")
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return {"id": ticket.resource_id}
    issue = Report(reporter_id=actor.id, kind=payload.kind, target_id=row.id, reason=payload.reason.strip())
    db.add(issue)
    db.flush()
    if ticket:
        ticket.resource_id = issue.id
    return {"id": issue.id}


def report_data(db, issue):
    obj = report_target(db, issue.kind, issue.target_id)
    parent = db.get(Record, obj.record_id) if isinstance(obj, RecordComment) else obj
    content = None
    if obj:
        if issue.kind == "user":
            content = f"{obj.display_name} {obj.bio}"
        elif issue.kind == "place":
            content = f"{obj.name} {obj.description}"
        else:
            content = obj.body
    log = db.scalars(
        select(ModerationAction).filter_by(report_id=issue.id).order_by(ModerationAction.created_at.desc())
    )
    return {
        "id": issue.id,
        "kind": issue.kind,
        "target_id": issue.target_id,
        "reason": issue.reason,
        "created_at": utc(issue.created_at),
        "version": issue.version,
        "status": issue.status,
        "content": content,
        "expires_at": utc(parent.expires_at) if isinstance(parent, Record) and parent.expires_at else None,
        "target_status": obj.status if obj else "unavailable",
        "media_ids": getattr(obj, "media_ids", []) if obj and obj.status == "active" else [],
        "history": [
            {
                "actor_id": action.actor_id,
                "reason": action.reason,
                "action": action.action,
                "created_at": utc(action.created_at),
            }
            for action in log
        ],
    }


@router.get("/admin/reports")
def reports(db: DB, actor: Actor, status: str | None = None, cursor: str | None = None, limit: int = 20):
    if actor.role != "admin":
        fail(403, "仅限管理员访问")
    q = select(Report).order_by(Report.created_at.desc(), Report.id.desc())
    if status:
        q = q.where(Report.status == status)
    return page([report_data(db, row) for row in db.scalars(q)], cursor, limit)


@router.post("/admin/reports/{rid}/decisions")
def decide(rid: str, payload: Decision, request: Request, actor: Actor, db: DB):
    if actor.role != "admin":
        fail(403, "仅限管理员访问")
    issue = db.scalar(select(Report).filter_by(id=rid).with_for_update())
    if not issue or not payload.reason.strip():
        fail(422, "请确认举报记录和处理理由")
    ticket = receipt(db, actor, request, payload.model_dump())
    if ticket and ticket.resource_id:
        return report_data(db, issue)
    check_version(issue, request)
    action = payload.action
    if action != "dismiss":
        row = report_target(db, issue.kind, issue.target_id)
        if not row:
            fail(409, "内容已撤回或删除")
        db.refresh(row, with_for_update=True)
        if issue.kind == "user":
            if row.role == "admin" or row.id == actor.id:
                fail(403, "请由其他管理员处理")
            if action == "suspend":
                row.status = "suspended"
                db.execute(delete(SessionToken).where(SessionToken.user_id == row.id))
            elif action == "restore":
                row.status = "active"
            else:
                fail(422, "请选择账号限制或恢复")
        elif action in ("hide", "restore"):
            row.status = "hidden" if action == "hide" else "active"
        else:
            fail(422, "请选择隐藏或恢复")
        row.version += 1
    issue.status = "resolved"
    log = ModerationAction(
        actor_id=actor.id, report_id=issue.id, action=action, reason=payload.reason.strip()
    )
    db.add(log)
    db.flush()
    if ticket:
        ticket.resource_id = log.id
    return report_data(db, issue)
