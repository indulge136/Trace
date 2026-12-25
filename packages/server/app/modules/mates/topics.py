import unicodedata
from typing import Any

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import DB, Actor, Record, User, check_version, fail, page

from .models import MatePost, MateTemplate, Topic, TopicAudit, TopicName
from .schemas import AliasInput, TemplateInput, TopicMerge, TopicRef, TopicUpdate

router = APIRouter(tags=["topics"])


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def topic_by_id(db: Session, topic_id: str) -> Topic | None:
    item = db.get(Topic, topic_id)
    while item and item.merged_into:
        item = db.get(Topic, item.merged_into)
    return item


def normalize_topic(db: Session, topic_id: str) -> str:
    item = topic_by_id(db, topic_id)
    return item.id if item else topic_id


def named_topic(db: Session, name: str) -> Topic | None:
    return db.scalar(
        select(Topic)
        .join(TopicName, Topic.id == TopicName.topic_id)
        .where(TopicName.normalized_name == normalized(name))
    )


def lookup_or_create(db: Session, value: str) -> Topic:
    key = normalized(value)
    if not key or len(value) > 80:
        fail(422, "主题名称请输入 1 至 80 个字")
    existing = named_topic(db, value)
    if existing:
        return existing
    try:
        with db.begin_nested():
            topic = Topic(name=value)
            db.add(topic)
            db.flush()
            db.add(TopicName(topic_id=topic.id, name=value, normalized_name=key, is_primary=True))
            db.flush()
        return topic
    except IntegrityError:
        # Another publication may have just inserted this name or alias.
        winner = named_topic(db, value)
        if not winner:
            raise
        return winner


def resolve_topics(db: Session, items: list) -> list[dict]:
    resolved: dict[str, dict] = {}
    for item in items:
        if isinstance(item, TopicRef):
            item = item.model_dump()
        if isinstance(item, str):
            item = {"name": item}
        if item.get("id"):
            topic = topic_by_id(db, item["id"])
        else:
            topic = lookup_or_create(db, (item.get("name") or "").strip())
        if not topic or topic.status != "active":
            fail(422, "所选主题已停用或不存在，请重新选择")
        resolved[topic.id] = {"id": topic.id, "name": topic.name}
    return list(resolved.values())


def canonical_topics(db: Session, items: list[dict]) -> list[dict]:
    result = []
    for item in items:
        if not item.get("id"):
            result.append(item)
            continue
        topic = topic_by_id(db, item["id"])
        if topic and topic.status == "active":
            new = {"id": topic.id, "name": topic.name}
            if new not in result:
                result.append(new)
    return result


def topic_dict(db: Session, item: Topic) -> dict:
    aliases = db.scalars(
        select(TopicName.name)
        .where(TopicName.topic_id == item.id, TopicName.is_primary.is_(False))
        .order_by(TopicName.name)
    ).all()
    return {
        "id": item.id,
        "name": item.name,
        "aliases": aliases,
        "rank": item.rank,
        "status": item.status,
        "version": item.version,
    }


def topics_list(db: Session, q: str = "", include_disabled: bool = False) -> list[dict]:
    key = normalized(q)
    names = select(TopicName.topic_id).where(TopicName.normalized_name.contains(key, autoescape=True))
    stmt = select(Topic).where(Topic.status != "merged")
    if not include_disabled:
        stmt = stmt.where(Topic.status == "active")
    if key:
        stmt = stmt.where(Topic.id.in_(names))
    topics = db.scalars(stmt.order_by(Topic.rank.desc(), Topic.name, Topic.id)).all()
    aliases: dict[str, list] = {}
    for alias in db.scalars(
        select(TopicName).where(TopicName.is_primary.is_(False)).order_by(TopicName.name)
    ):
        aliases.setdefault(alias.topic_id, []).append(alias.name)
    results = [
        {
            "id": t.id,
            "name": t.name,
            "aliases": aliases.get(t.id, []),
            "status": t.status,
            "rank": t.rank,
            "version": t.version,
        }
        for t in topics
    ]
    if key:

        def quality(row: dict) -> int:
            labels = [normalized(value) for value in [row["name"], *row["aliases"]]]
            if key in labels:
                return 0
            return 1 if any(label.startswith(key) for label in labels) else 2

        results.sort(key=quality)
    return results


def require_admin(actor: User) -> None:
    if actor.role != "admin":
        fail(403, "仅管理员可以维护主题目录")


def locked_topic(db: Session, topic_id: str) -> Topic:
    topic = db.scalar(select(Topic).where(Topic.id == topic_id).with_for_update())
    if not topic or topic.status == "merged":
        fail(404, "该主题不存在或已归并")
    return topic


@router.get("/topics")
def get_topics(db: DB, q: str = "", cursor: str | None = None, limit: int = Query(20, ge=1, le=100)):
    return page(topics_list(db, q), cursor, limit)


@router.get("/admin/topics")
def admin_topics(db: DB, actor: Actor, q: str = "", cursor: str | None = None):
    require_admin(actor)
    return page(topics_list(db, q, True), cursor, 50)


@router.post("/admin/topics", status_code=201)
def add_topic(db: DB, actor: Actor, body: TopicRef):
    require_admin(actor)
    if not body.name:
        fail(422, "请填写主题名称")
    topic = lookup_or_create(db, body.name)
    db.add(TopicAudit(actor_id=actor.id, action="create", topic_id=topic.id, details={"name": body.name}))
    return topic_dict(db, topic)


@router.patch("/admin/topics/{topic_id}")
def change_topic(topic_id: str, body: TopicUpdate, request: Request, db: DB, actor: Actor):
    require_admin(actor)
    item = locked_topic(db, topic_id)
    check_version(item, request)
    item.status = body.status
    item.rank = body.rank
    if body.aliases is not None:
        write_aliases(db, item, body.aliases)
    db.add(TopicAudit(actor_id=actor.id, action="update", topic_id=item.id, details=body.model_dump()))
    db.flush()
    return topic_dict(db, item)


@router.put("/admin/topics/{topic_id}/aliases")
def set_aliases(topic_id: str, body: AliasInput, request: Request, db: DB, actor: Actor):
    require_admin(actor)
    item = locked_topic(db, topic_id)
    check_version(item, request)
    write_aliases(db, item, body.aliases)
    db.add(TopicAudit(actor_id=actor.id, action="aliases", topic_id=item.id, details=body.model_dump()))
    return topic_dict(db, item)


def write_aliases(db: Session, item: Topic, aliases: list[str]) -> None:
    wanted = {normalized(name): name for name in aliases}
    wanted.pop(normalized(item.name), None)
    for old in db.scalars(
        select(TopicName).where(TopicName.topic_id == item.id, TopicName.is_primary.is_(False))
    ):
        if old.normalized_name in wanted:
            old.name = wanted.pop(old.normalized_name)
        else:
            db.delete(old)
    for key, name in wanted.items():
        db.add(TopicName(topic_id=item.id, name=name, normalized_name=key))
    try:
        db.flush()
    except IntegrityError:
        fail(409, "名称已被其他主题或别名使用，请核对后再试")


def replace_refs(values: list[dict], source_id: str, target: Topic) -> list[dict]:
    updated = []
    for old in values:
        replacement = old
        if old.get("id") == source_id:
            replacement = {"id": target.id, "name": target.name}
        if replacement not in updated:
            updated.append(replacement)
    return updated


@router.post("/admin/topics/merge")
def merge_topics(body: TopicMerge, db: DB, actor: Actor):
    from app.modules.places import Question

    require_admin(actor)
    if body.source_id == body.target_id:
        fail(422, "请选择两个不同的主题")
    locked = {tid: locked_topic(db, tid) for tid in sorted((body.source_id, body.target_id))}
    source, target = locked[body.source_id], locked[body.target_id]
    if target.status != "active":
        fail(409, "目标主题已停用")
    source.merged_into = target.id
    source.status = "merged"
    source.version += 1
    target.version += 1
    for name in db.scalars(select(TopicName).where(TopicName.topic_id == source.id)):
        name.topic_id = target.id
        name.is_primary = False
    for model in (MatePost, MateTemplate, Record, Question):
        fields = ("topics", "preferences") if model in (MatePost, MateTemplate) else ("topics",)
        for obj in db.scalars(select(model).order_by(model.id).with_for_update()):
            changed = False
            for field in fields:
                previous = getattr(obj, field) or []
                replaced = replace_refs(previous, source.id, target)
                if previous != replaced:
                    setattr(obj, field, replaced)
                    changed = True
            if changed:
                obj.version += 1
    db.add(TopicAudit(actor_id=actor.id, action="merge", topic_id=target.id, details=body.model_dump()))
    db.flush()
    return topic_dict(db, target)


@router.get("/mate-templates")
def templates(db: DB):
    return {
        "items": [
            template_dict(db, item) for item in db.scalars(select(MateTemplate).order_by(MateTemplate.name))
        ]
    }


def template_dict(db: Session, item: MateTemplate) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "mode": item.mode,
        "body": item.body,
        "topics": canonical_topics(db, item.topics),
        "preferences": canonical_topics(db, item.preferences),
        "version": item.version,
    }


@router.post("/admin/mate-templates", status_code=201)
def save_template(body: TemplateInput, db: DB, actor: Actor):
    require_admin(actor)
    row = MateTemplate(
        name=body.name,
        mode=body.mode,
        body=body.body,
        topics=resolve_topics(db, body.topics),
        preferences=resolve_topics(db, body.preferences),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        fail(409, "模板名称已存在")
    return template_dict(db, row)


@router.delete("/admin/mate-templates/{template_id}", status_code=204)
def delete_template(template_id: str, db: DB, actor: Actor):
    require_admin(actor)
    row = db.get(MateTemplate, template_id)
    if not row:
        fail(404, "模板不存在")
    db.delete(row)
    return Response(status_code=204)
