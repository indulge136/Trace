from collections import defaultdict
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.core import (
    DB,
    Actor,
    Place,
    Record,
    Subscription,
    User,
    Viewer,
    ancestor_ids,
    blocked,
    blocked_ids,
    check_version,
    descendant_ids,
    fail,
    get_place,
    notify,
    now,
    page,
    place_dict,
    public_user,
    receipt,
    utc,
)
from app.media import bind_media

from .directory import norm
from .models import Answer, Question, QuestionNote
from .schemas import (
    AnswerChange,
    AnswerInput,
    Message,
    QuestionChange,
    QuestionInput,
    QuestionStatus,
)

router = APIRouter(tags=["地点问答"])


def state_of(q: Question) -> str:
    if q.closed_at:
        return "closed"
    if q.due_at and utc(q.due_at) <= now():
        return "expired"
    return "open"


def get_question(db: DB, qid: str, viewer: User | None, *, lock=False) -> Question:
    stmt = select(Question).where(Question.id == qid, Question.status == "active")
    question = db.scalar(stmt.with_for_update() if lock else stmt)
    if not question or blocked(db, viewer.id if viewer else None, question.asker_id):
        fail(404, "这条问题暂时无法查看")
    author = db.get(User, question.asker_id)
    if not author or author.status != "active":
        fail(404, "这条问题暂时无法查看")
    get_place(db, question.node_id)
    return question


def answer_dict(db: DB, a: Answer) -> dict:
    return {
        "id": a.id,
        "question_id": a.question_id,
        "author": public_user(db.get(User, a.author_id)),
        "body": a.body,
        "source": a.source,
        "observed_date": a.observed_date,
        "media_ids": a.media_ids,
        "helpful": a.helpful_at is not None,
        "created_at": utc(a.created_at),
        "updated_at": utc(a.updated_at),
        "version": a.version,
    }


def visible_answers(db: DB, ids, denied: set[str]):
    result = defaultdict(list)
    if ids:
        stmt = (
            select(Answer)
            .join(User, User.id == Answer.author_id)
            .where(
                Answer.question_id.in_(ids),
                Answer.status == "active",
                User.status == "active",
                Answer.author_id.not_in(denied),
            )
        )
        for answer in db.scalars(stmt):
            result[answer.question_id].append(answer)
    return result


def serialize_question(db: DB, q: Question, answers: list[Answer], notes: list[QuestionNote]) -> dict:
    from app.modules.mates import canonical_topics

    answers = sorted(
        answers,
        key=lambda a: (
            a.helpful_at is not None,
            a.observed_date or utc(a.created_at).date(),
            utc(a.created_at),
            a.id,
        ),
        reverse=True,
    )
    return {
        "id": q.id,
        "body": q.body,
        "author": public_user(db.get(User, q.asker_id)),
        "node_id": q.node_id,
        "place": place_dict(db.get(Place, q.node_id)),
        "topics": canonical_topics(db, q.topics),
        "media_ids": q.media_ids,
        "version": q.version,
        "status": state_of(q),
        "due_at": utc(q.due_at) if q.due_at else None,
        "created_at": utc(q.created_at),
        "updated_at": utc(q.updated_at),
        "answers": [answer_dict(db, a) for a in answers],
        "answer_count": len(answers),
        "notes": [{"id": n.id, "body": n.body, "created_at": utc(n.created_at)} for n in notes],
    }


def question_dict(db: DB, q: Question, viewer: User | None) -> dict | None:
    if not q or q.status != "active":
        return None
    author = db.get(User, q.asker_id)
    place = db.get(Place, q.node_id)
    denied = blocked_ids(db, viewer)
    if (
        not author
        or author.status != "active"
        or author.id in denied
        or not place
        or place.status != "active"
        or place.scope != "public"
    ):
        return None
    answers = visible_answers(db, [q.id], denied)[q.id]
    notes = list(
        db.scalars(
            select(QuestionNote).where(QuestionNote.question_id == q.id).order_by(QuestionNote.created_at)
        )
    )
    result = serialize_question(db, q, answers, notes)
    if viewer and viewer.id == q.asker_id:
        result["can_edit_body"] = not has_received_answer(db, q.id)
    return result


def has_received_answer(db: DB, question_id: str) -> bool:
    return db.scalar(select(Answer.id).where(Answer.question_id == question_id).limit(1)) is not None


def visible_questions(db: DB, viewer: User | None, node_ids: set[str] | None = None):
    denied = blocked_ids(db, viewer)
    stmt = (
        select(Question)
        .join(User, User.id == Question.asker_id)
        .join(Place, Place.id == Question.node_id)
        .where(
            Question.status == "active",
            User.status == "active",
            Place.status == "active",
            Place.scope == "public",
            Question.asker_id.not_in(denied),
        )
    )
    if node_ids is not None:
        stmt = stmt.where(Question.node_id.in_(node_ids))
    questions = list(db.scalars(stmt.order_by(Question.created_at.desc(), Question.id)))
    answers = visible_answers(db, [q.id for q in questions], denied)
    return questions, answers


def search_questions(
    db: DB,
    viewer: User | None,
    q: str = "",
    node_id: str | None = None,
    scope: str = "all",
    state: str | None = None,
    author_id: str | None = None,
):
    if scope in ("asked", "answered", "following", "relevant") and not viewer:
        fail(401, "登录后可查看个人问答")
    nodes = descendant_ids(db, get_place(db, node_id).id) if node_id else None
    if scope == "following":
        followed = set()
        for place_id in db.scalars(select(Subscription.node_id).where(Subscription.user_id == viewer.id)):
            followed.update(descendant_ids(db, place_id))
        nodes = followed if nodes is None else nodes & followed
    if scope == "relevant":
        from app.modules.records import record_dict

        visits = db.scalars(
            select(Record).where(
                Record.status == "active",
                Record.author_id == viewer.id,
                Record.visibility == "public",
                Record.share_active,
                Record.display_location_id.is_not(None),
                Record.occurred_at >= now() - timedelta(days=30),
            )
        )
        visited = {r.display_location_id for r in visits if record_dict(db, r, viewer, public=True)}
        nodes = visited if nodes is None else nodes & visited
    rows, answers = visible_questions(db, viewer, nodes)
    notes = defaultdict(list)
    if rows:
        for n in db.scalars(
            select(QuestionNote)
            .where(QuestionNote.question_id.in_([a.id for a in rows]))
            .order_by(QuestionNote.created_at)
        ):
            notes[n.question_id].append(n)
    needle = norm(q)
    results = []
    for item in rows:
        if author_id and item.asker_id != author_id:
            continue
        status = state_of(item)
        responses = answers[item.id]
        if state in ("pending", "unanswered", "waiting") or scope == "waiting":
            if responses or status != "open":
                continue
        elif state and state != "all" and state != status:
            continue
        if scope == "asked" and item.asker_id != viewer.id:
            continue
        if scope == "answered" and not any(a.author_id == viewer.id for a in responses):
            continue
        if scope == "relevant" and (
            status != "open" or item.asker_id == viewer.id or any(a.author_id == viewer.id for a in responses)
        ):
            continue
        card = serialize_question(db, item, responses, notes[item.id])
        matches = []
        if needle:
            matches = [a.id for a in responses if needle in norm(a.body)]
            parts = [item.body, *(n.body for n in notes[item.id]), *(t["name"] for t in card["topics"])]
            if not matches and not any(needle in norm(s) for s in parts):
                continue
        results.append({**card, "matched_answer_ids": matches})
    return results


@router.get("/questions")
def list_questions(
    db: DB,
    viewer: Viewer,
    q: str = "",
    node_id: str | None = None,
    scope: str = "all",
    state: str | None = None,
    author_id: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
):
    rows = search_questions(db, viewer, q, node_id, scope, state, author_id)
    data = page(rows, cursor, limit)
    if viewer and scope == "answered":
        data["helpful_count"] = sum(
            a["helpful"] for row in rows for a in row["answers"] if a["author"]["id"] == viewer.id
        )
    return data


@router.get("/questions/{qid}")
def load_question(qid: str, db: DB, viewer: Viewer):
    result = question_dict(db, get_question(db, qid, viewer), viewer)
    if not result:
        fail(404, "这条问题暂时无法查看")
    return result


def resolve(db: DB, terms: list):
    from app.modules.mates import resolve_topics

    return resolve_topics(db, [{"name": t} if isinstance(t, str) else t for t in terms])


def valid_due(value):
    if value and utc(value) <= now():
        fail(422, "请选择将来的截止时间")
    return value


@router.post("/questions", status_code=201)
def create_question(body: QuestionInput, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, body.model_dump(mode="json"))
    if ticket and ticket.resource_id:
        return load_question(ticket.resource_id, db, actor)
    node = get_place(db, body.node_id)
    if node.scope != "public":
        fail(422, "请在公开地点提问")
    question = Question(
        asker_id=actor.id,
        node_id=node.id,
        body=body.body,
        topics=resolve(db, body.topics),
        due_at=valid_due(body.due_at),
        media_ids=body.media_ids,
    )
    db.add(question)
    db.flush()
    if ticket:
        ticket.resource_id = question.id
    bind_media(db, actor, body.media_ids, "question", question.id)
    following = db.scalars(
        select(Subscription.user_id).where(Subscription.node_id.in_(ancestor_ids(db, node.id))).distinct()
    )
    for follower in following:
        notify(db, follower, actor.id, "question", question.id, "关注的地点有新问题")
    return question_dict(db, question, actor)


def owned(db: DB, qid: str, actor: User, request: Request) -> Question:
    q = get_question(db, qid, actor, lock=True)
    if q.asker_id != actor.id:
        fail(403, "仅提问者可管理这条问题")
    check_version(q, request)
    return q


@router.patch("/questions/{qid}")
def edit_question(qid: str, body: QuestionChange, db: DB, actor: Actor, request: Request):
    question = owned(db, qid, actor, request)
    fields = body.model_fields_set
    if "due_at" in fields:
        question.due_at = valid_due(body.due_at)
    if fields - {"due_at"}:
        if has_received_answer(db, qid):
            fail(409, "已经收到过回答，请用追加说明补充问题")
        if body.body is not None:
            question.body = body.body
        if body.topics is not None:
            question.topics = resolve(db, body.topics)
        if body.media_ids is not None:
            bind_media(db, actor, body.media_ids, "question", qid)
            question.media_ids = body.media_ids
    db.flush()
    return question_dict(db, question, actor)


@router.post("/questions/{qid}/notes", status_code=201)
def add_note(qid: str, body: Message, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, body.model_dump(mode="json"))
    if ticket and ticket.resource_id:
        return load_question(ticket.resource_id, db, actor)
    q = owned(db, qid, actor, request)
    if ticket:
        ticket.resource_id = q.id
    db.add(QuestionNote(question_id=qid, body=body.body))
    db.flush()
    return question_dict(db, q, actor)


@router.put("/questions/{qid}/status")
def change_status(qid: str, body: QuestionStatus, db: DB, actor: Actor, request: Request):
    q = owned(db, qid, actor, request)
    if "due_at" in body.model_fields_set:
        q.due_at = valid_due(body.due_at)
    if body.status == "open":
        valid_due(q.due_at)
        q.closed_at = None
    else:
        q.closed_at = q.closed_at or now()
    db.flush()
    return question_dict(db, q, actor)


@router.delete("/questions/{qid}", status_code=204)
def remove_question(qid: str, db: DB, actor: Actor, request: Request):
    q = owned(db, qid, actor, request)
    q.status = "deleted"
    return Response(status_code=204)


def check_observation(actor: User, observed: date | None):
    try:
        zone = ZoneInfo(actor.timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        zone = ZoneInfo("UTC")
    if observed and observed > now().astimezone(zone).date():
        fail(422, "观察日期不能晚于今天")


@router.post("/questions/{qid}/answers", status_code=201)
def add_answer(qid: str, body: AnswerInput, db: DB, actor: Actor, request: Request):
    ticket = receipt(db, actor, request, body.model_dump(mode="json"))
    if ticket and ticket.resource_id:
        item, _ = answer_for_update(db, ticket.resource_id, actor)
        return answer_dict(db, item)
    q = get_question(db, qid, actor, lock=True)
    if q.asker_id == actor.id:
        fail(403, "提问者可用追加说明补充信息")
    if state_of(q) != "open":
        fail(409, "这条问题已结束，暂时无法提交回答")
    check_observation(actor, body.observed_date)
    a = Answer(author_id=actor.id, question_id=qid, **body.model_dump())
    db.add(a)
    db.flush()
    if ticket:
        ticket.resource_id = a.id
    bind_media(db, actor, a.media_ids, "answer", a.id)
    notify(db, q.asker_id, actor.id, "answer", a.id, "你的问题收到新回答")
    return answer_dict(db, a)


def answer_for_update(db: DB, aid: str, actor: User):
    a = db.scalar(select(Answer).where(Answer.id == aid, Answer.status == "active").with_for_update())
    if not a or blocked(db, a.author_id, actor.id) or db.get(User, a.author_id).status != "active":
        fail(404, "这条回答暂时无法查看")
    return a, get_question(db, a.question_id, actor, lock=True)


@router.patch("/answers/{aid}")
def change_answer(aid: str, body: AnswerChange, db: DB, actor: Actor, request: Request):
    a, q = answer_for_update(db, aid, actor)
    if actor.id != a.author_id:
        fail(403, "仅答主可编辑回答")
    changes = body.model_dump(exclude_unset=True)
    if "body" in changes and not changes["body"]:
        fail(422, "请填写回答")
    if "observed_date" in changes:
        check_observation(actor, changes["observed_date"])
    if "media_ids" in changes and changes["media_ids"] is None:
        changes["media_ids"] = []
    if any(getattr(a, key) != value for key, value in changes.items()):
        check_version(a, request)
        if "media_ids" in changes:
            bind_media(db, actor, changes["media_ids"], "answer", aid)
        for key, value in changes.items():
            setattr(a, key, value)
        a.helpful_at = None
        notify(db, q.asker_id, actor.id, "answer", a.id, "一条回答已修改，请重新查看")
        db.flush()
    return answer_dict(db, a)


@router.delete("/answers/{aid}", status_code=204)
def delete_answer(aid: str, db: DB, actor: Actor, request: Request):
    a, _ = answer_for_update(db, aid, actor)
    if actor.id != a.author_id:
        fail(403, "仅答主可删除回答")
    check_version(a, request)
    a.status = "deleted"
    return Response(status_code=204)


def mark_helpful(aid: str, value: bool, db: DB, actor: Actor, request: Request):
    a, q = answer_for_update(db, aid, actor)
    if actor.id != q.asker_id:
        fail(403, "仅提问者可标记有帮助")
    if bool(a.helpful_at) != value:
        check_version(a, request)
        a.helpful_at = now() if value else None
        if value:
            notify(db, a.author_id, actor.id, "answer", a.id, "提问者觉得你的回答有帮助")
        db.flush()
    return answer_dict(db, a)


@router.put("/answers/{aid}/helpful")
def add_helpful(aid: str, db: DB, actor: Actor, request: Request):
    return mark_helpful(aid, True, db, actor, request)


@router.delete("/answers/{aid}/helpful")
def remove_helpful(aid: str, db: DB, actor: Actor, request: Request):
    return mark_helpful(aid, False, db, actor, request)
