import os
from datetime import timedelta

from sqlalchemy import delete, select

from app.core import (
    MediaAsset,
    Notification,
    Place,
    User,
    blocked,
    distance_m,
    fail,
    get_place,
    notify,
    now,
    uid,
    utc,
)
from app.media import bind_media
from app.modules import maps

from . import preview, rewards
from .models import Case, Claim, Event, Report, Task

ACTIVE = {"claimed", "observing", "revision", "submitted"}
DONE = {"accepted", "expired", "cancelled", "rejected"}
MIN15 = timedelta(minutes=15)
THANKS_NOTICE = "收到一封互助回信"
LABEL = {
    "open": "委托已开放",
    "claimed": "有人接单了",
    "observing": "已开始现场观察",
    "submitted": "报告待验收",
    "revision": "需要补充报告",
    "disputed": "委托进入争议处理",
    "accepted": "验收通过，积分已发放",
    "expired": "委托超时，积分已退回",
    "cancelled": "委托已取消",
    "rejected": "裁决退回积分",
}


def enabled():
    mode = os.getenv("TRACE_VISITS_MODE") or "community"
    if mode == "community":
        return True
    return mode == "demo" and any(
        os.getenv(name) == "1" for name in ("TRACE_SAMPLE", "TRACE_TESTING", "TRACE_E2E")
    )


def claim_of(db, t):
    if t.helper_id:
        return db.scalar(select(Claim).filter_by(task_id=t.id, helper_id=t.helper_id))


def case_of(db, t):
    return db.scalar(select(Case).filter_by(task_id=t.id))


def unsafe(db, t):
    p = db.get(Place, t.place_id)
    return (
        not p
        or p.status != "active"
        or p.scope != "public"
        or p.kind != "place"
        or any(
            db.get(User, i).status != "active"
            for i in (t.helper_id, t.requester_id)
            if i
        )
        or blocked(db, t.helper_id, t.requester_id)
    )


def event(db, t, actor, action):
    db.add(Event(task_id=t.id, actor_id=actor, action=action, status=t.status))


def advance(db, t, status, deadline=None, actor=None, action=None):
    t.status = status
    t.next_action_at = deadline
    event(db, t, actor, action or status)
    label = LABEL[status]
    if not t.amount:
        label = {
            "accepted": "已确认收到，感谢顺路帮忙",
            "expired": "免费互助已超时",
            "rejected": "本次互助未通过验收",
        }.get(status, label)
    for person in [t.requester_id, t.helper_id]:
        if person:
            notify(db, person, actor, "visit", t.id, label)
    db.flush()


def release_slot(db, t, stamp):
    claim = claim_of(db, t)
    if claim and claim.active_task:
        claim.active_task = claim.active_helper = None
        claim.released_at = stamp
        db.flush()


def drop_draft(db, t):
    draft = db.scalar(select(Report).filter_by(task_id=t.id, submitted_at=None))
    if draft:
        for asset in db.scalars(
            select(MediaAsset).filter_by(kind="visit", target_id=draft.id)
        ):
            asset.kind = "temporary"
            asset.target_id = None
        db.delete(draft)


def finish(db, t, status, actor=None):
    release_slot(db, t, now())
    drop_draft(db, t)
    rewards.settle(db, t, status == "accepted")
    advance(db, t, status, actor=actor)


def dispute(db, t, reason, stamp, actor=None):
    db.add(Case(task_id=t.id, reason=reason))
    release_slot(db, t, stamp)
    advance(db, t, "disputed", stamp + timedelta(hours=48), actor)


def abandon(db, t, stamp, actor=None):
    release_slot(db, t, stamp)
    cutoff = utc(t.ends_at) - MIN15
    if stamp >= cutoff:
        finish(db, t, "expired", actor)
    else:
        t.helper_id = None
        advance(db, t, "open", cutoff, actor, "release")


def expire(db, t, stamp):
    """Caller holds task lock. Return True only if durable state advanced."""
    if t.status in DONE:
        return False
    if t.status != "disputed" and unsafe(db, t):
        t.version += 1
        if t.status == "open":
            finish(db, t, "cancelled")
        else:
            dispute(db, t, "地点或双方访问权限变化，请核对履约记录", stamp)
        return True
    if not t.next_action_at or utc(t.next_action_at) > stamp:
        return False
    t.version += 1
    if t.status == "claimed":
        abandon(db, t, stamp)
    elif t.status == "revision":
        dispute(db, t, "补充时间已截止", stamp)
    elif t.status == "disputed":
        for admin in db.scalars(select(User).filter_by(role="admin", status="active")):
            notify(db, admin.id, None, "visit_admin", t.id, "有帮我看看争议等待裁决")
        event(db, t, None, "escalate")
        t.next_action_at = None
    else:
        finish(db, t, "accepted" if t.status == "submitted" else "expired")
    return True


def publish(db, actor, data, task_id=None):
    if not enabled():
        fail(403, "当前未开放帮我看看")
    place = get_place(db, data.place_id)
    if place.kind != "place":
        fail(422, "请选择公开的具体地点")
    if (
        task_id is None
        and maps.online()
        and (
            place.provider != "amap"
            or not place.external_id
            or place.lat is None
            or place.lon is None
        )
    ):
        fail(422, "请从高德搜索结果中选择门店或景点")
    cutoff = utc(data.ends_at) - MIN15
    if now() >= cutoff:
        fail(422, "请给接单人预留至少 15 分钟")
    t = Task(
        id=task_id or uid(),
        place_id=place.id,
        place_name=place.name,
        requester_id=actor.id,
        amount=data.reward.amount,
        decision={"max_wait_minutes": data.max_wait_minutes},
        questions=[q.model_dump() for q in data.questions],
        **data.model_dump(
            exclude={
                "place_id",
                "questions",
                "reward",
                "max_wait_minutes",
                "starts_at",
                "ends_at",
                "due_at",
                "planned_visit_at",
            }
        ),
        starts_at=utc(data.starts_at),
        ends_at=utc(data.ends_at),
        due_at=utc(data.due_at),
        planned_visit_at=utc(data.planned_visit_at) if data.planned_visit_at else None,
    )
    db.add(t)
    db.flush()
    rewards.reserve(db, t)
    advance(db, t, "open", cutoff, actor.id)
    return t


def take(db, t, user, data, stamp):
    if not enabled():
        fail(403, "暂停接单")
    if user == t.requester_id:
        fail(403, "不能接自己的委托")
    if t.status != "open":
        fail(409, "该委托暂不可接")
    if db.scalar(select(Claim.id).filter_by(task_id=t.id, helper_id=user)):
        fail(409, "已释放的委托不能再次接取")
    if db.scalar(select(Claim.id).filter_by(active_helper=user)):
        fail(409, "请先完成当前接单")
    db.add(Claim(helper_id=user, task_id=t.id, active_helper=user, active_task=t.id))
    t.helper_id = user
    advance(
        db,
        t,
        "claimed",
        min(utc(t.ends_at), max(utc(t.starts_at), stamp) + MIN15),
        user,
    )


def check_in(db, t, user, data, stamp):
    if t.status != "claimed" or not utc(t.starts_at) <= stamp < utc(t.ends_at):
        fail(409, "请在约定观察时段开始")
    c = claim_of(db, t)
    c.checked_in_at = stamp
    c.proximity = "现场细节核对"
    p = db.get(Place, t.place_id)
    poi = preview.location(t)
    lat, lon = (poi["lat"], poi["lon"]) if poi else (p.lat, p.lon)
    if all(x is not None for x in (lat, lon, data.lat, data.lon, data.accuracy)):
        c.proximity = (
            "定位精度不足"
            if data.accuracy > 100
            else (
                "定位在附近"
                if distance_m(lat, lon, data.lat, data.lon) <= 200
                else "定位距离较远"
            )
        )
    advance(db, t, "observing", t.due_at, user)


def deliver(db, t, user, data, stamp, draft):
    c = claim_of(db, t)
    if t.status not in ("observing", "revision") or c.id != data.claim_id:
        fail(409, "当前轮次不可交付")
    questions = {q["id"]: q for q in t.questions}
    ids = {a.question_id for a in data.answers}
    if len(ids) != len(data.answers) or not ids <= questions.keys():
        fail(422, "请核对问题编号")
    if not draft:
        if ids != questions.keys():
            fail(422, "请逐项作答")
        if all(a.source in ("unknown", "opinion") for a in data.answers):
            fail(422, "至少提供一项可核对的现场依据")
        for a in data.answers:
            q = questions[a.question_id]
            if len(a.body) < 4 or not a.observed_at:
                fail(422, "请补充具体观察时间及现场细节")
            if (
                not utc(c.checked_in_at).replace(second=0, microsecond=0)
                <= a.observed_at
                < utc(t.ends_at)
                or a.observed_at > stamp
            ):
                fail(422, "观察时间应在签到后、观察结束前，且不能晚于当前时间")
            if q["priority"] and a.source == "unknown":
                fail(422, "关键项请按约提供替代依据，无法核对可申请争议")
            # A revision adds context to an immutable first report, including its evidence.
            if (
                not t.revision
                and q["evidence"] == "photo_or_detail"
                and not a.media_ids
                and a.source not in ("no_photo", "closed")
            ):
                fail(422, "请添加现场图，禁拍时请选禁拍并填写替代细节")
            if a.minutes is not None and (
                q["type"] != "queue" or a.source != "observed"
            ):
                fail(422, "只有实测排队才填写等待分钟数")
    media = [m for a in data.answers for m in a.media_ids]
    edition = 2 if t.revision else 1
    r = db.scalar(select(Report).filter_by(claim_id=c.id, edition=edition))
    if not r:
        r = Report(id=uid(), task_id=t.id, claim_id=c.id, edition=edition)
        db.add(r)
    r.answers = [a.model_dump(mode="json") for a in data.answers]
    r.media_ids = media
    bind_media(db, db.get(User, user), media, "visit", r.id)
    if not draft:
        r.submitted_at = stamp
        release_slot(db, t, stamp)
        advance(db, t, "submitted", stamp + timedelta(hours=24), user)
    db.flush()


def review(db, t, user, data, stamp):
    if t.status not in ("submitted", "revision"):
        fail(409, "当前不可验收")
    if data.action == "accept":
        finish(db, t, "accepted", user)
    else:
        if t.revision:
            fail(409, "每单最多补充一次")
        if (
            not data.reason
            or not data.question_ids
            or not set(data.question_ids) <= {q["id"] for q in t.questions}
        ):
            fail(422, "请选择原题并说明需要补充的细节")
        t.revision = data.model_dump()
        advance(db, t, "revision", stamp + timedelta(hours=2), user)


def send_thanks(db, t, body, stamp):
    if t.status != "accepted" or not t.helper_id:
        fail(409, "完成验收后才可以回信")
    if t.thanked_at:
        fail(409, "这次互助已经回过信了")
    t.thanks_body = body
    t.thanked_at = stamp
    event(db, t, t.requester_id, "thanks")
    notify(db, t.helper_id, t.requester_id, "visit", t.id, THANKS_NOTICE)


def withdraw_thanks(db, t):
    if t.status != "accepted" or not t.thanks_body:
        fail(409, "没有可收回的回信")
    # Retain the timestamp so a one-off acknowledgment cannot become a message channel.
    t.thanks_body = None
    event(db, t, t.requester_id, "withdraw-thanks")
    db.execute(
        delete(Notification).filter_by(
            kind="visit",
            target_id=t.id,
            actor_id=t.requester_id,
            recipient_id=t.helper_id,
            text=THANKS_NOTICE,
        )
    )


def media_allowed(db, asset, user):
    r = db.get(Report, asset.target_id)
    if not r or not user or asset.id not in r.media_ids:
        return False
    t = db.get(Task, r.task_id)
    if user.id == t.helper_id and not unsafe(db, t):
        return True
    if not r.submitted_at:
        return False
    if user.id == t.requester_id:
        return not unsafe(db, t)
    case = case_of(db, t)
    allowed = (
        user.role == "admin"
        and case
        and case.assigned_to == user.id
        and t.status == "disputed"
    )
    if allowed:
        event(db, t, user.id, "read_media")
    return allowed
