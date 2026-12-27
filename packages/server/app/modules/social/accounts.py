import json
import os
import re
from datetime import timedelta
from tempfile import SpooledTemporaryFile
from typing import Annotated, Literal
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import delete, func, or_, select, update

from app.core import (
    COOKIE,
    DB,
    Actor,
    Block,
    Favorite,
    MediaAsset,
    Notification,
    Place,
    Record,
    SessionToken,
    Subscription,
    User,
    Viewer,
    blocked_ids,
    check_version,
    fail,
    get_user,
    login_session,
    logout_session,
    now,
    page,
    public_user,
    token_hash,
    utc,
)

from .models import (
    ContactRequest,
    Conversation,
    ExportJob,
    FriendRequest,
    Group,
    GroupMember,
    Invite,
)
from .relationships import end_connections, friend_list, relation

router = APIRouter()
hasher = PasswordHasher()


class Credentials(BaseModel):
    handle: str = Field(max_length=64)
    password: str = Field(max_length=256)
    display_name: str | None = Field(None, max_length=30)


class QuickRecordSettings(BaseModel):
    shown: list[Literal[
        "text", "photo", "voice", "location", "time", "topics", "review", "audience", "shortcuts", "drafts"
    ]] = Field(max_length=10)
    photo_limit: Literal[1, 3, 9]
    visibility: Literal["private", "selected", "public"]
    share_duration: Literal["30m", "2h", "tonight", "24h"] | None
    show_location: bool
    review: bool
    topics: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]] = Field(
        max_length=20
    )

    @model_validator(mode="after")
    def validate_editor(self):
        fields = set(self.shown)
        content = fields & {"text", "photo", "voice"}
        if len(fields) != len(self.shown) or (not content and "location" not in fields):
            raise ValueError("请至少保留文字、照片、语音或地点中的一项")
        if "review" in fields and (not content or "location" not in fields):
            raise ValueError("探店需要地点和至少一种内容")
        if self.visibility != "private" and "audience" not in fields:
            raise ValueError("分享给他人时必须显示可见范围")
        if (self.topics and "topics" not in fields) or (self.review and "review" not in fields):
            raise ValueError("默认主题和探店信息需在编辑时展示")
        return self


class Preferences(BaseModel):
    allow_stranger_contact: bool = True
    personalization: bool = False
    show_interests: bool = True
    discoverable: bool = False
    default_recipient_ids: list[str] = Field(default_factory=list)
    muted: list[str] = Field(default_factory=list)
    home_node_id: str | None = None
    quick_record: QuickRecordSettings | None = None


class ProfileInput(BaseModel):
    display_name: str | None = Field(None, max_length=30)
    bio: str | None = Field(None, max_length=240)
    avatar_id: str | None = None
    timezone: str | None = None
    settings: Preferences | None = None
    interests: list[str] | None = Field(None, max_length=25)


class PasswordState(BaseModel):
    current_password: str = Field(max_length=256)


class PasswordChange(PasswordState):
    new_password: str = Field(max_length=256)


def password_hash(password):
    if len(password) < 8 or not password.strip():
        fail(422, "密码至少需要 8 个字符")
    return hasher.hash(password)


def verify_password(user, password):
    if user:
        try:
            if hasher.verify(user.password_hash, password):
                return
        except (VerificationError, InvalidHashError):
            pass
    fail(401, "用户号或密码有误", "INVALID_PASSWORD")


def profile_settings(settings):
    # Earlier quick-record presets could hide the location-sharing switch while leaving it on.
    quick = settings.get("quick_record")
    if quick and quick.get("show_location") and not {"location", "audience"}.issubset(quick.get("shown", [])):
        return {**settings, "quick_record": {**quick, "show_location": False}}
    return settings


def me_dict(db, actor):
    from .messaging import unread_total
    from app.modules.visits.models import Task

    return {
        **public_user(actor),
        "role": actor.role,
        "timezone": actor.timezone,
        "settings": {**Preferences().model_dump(), **profile_settings(actor.settings)},
        "interests": actor.interests,
        "version": actor.version,
        "unread_count": unread_total(db, actor),
        "has_visits": bool(db.scalar(select(Task.id).where(
            (Task.requester_id == actor.id) | (Task.helper_id == actor.id)
        ).limit(1))),
    }


@router.post("/auth/register", status_code=201)
def register(payload: Credentials, db: DB, request: Request, response: Response):
    handle = payload.handle.strip().casefold()
    if not re.fullmatch(r"[a-z0-9_-]{3,40}", handle):
        fail(422, "用户号需为 3 到 40 位英文字母、数字、下划线或短横线")
    if db.scalar(select(User.id).filter_by(handle=handle)):
        fail(409, "该用户号已被使用")
    actor = User(
        handle=handle,
        display_name=(payload.display_name or "").strip() or handle,
        password_hash=password_hash(payload.password),
    )
    db.add(actor)
    db.flush()
    logout_session(db, request, response)
    login_session(db, actor, response)
    return me_dict(db, actor)


@router.post("/auth/login")
def login(payload: Credentials, db: DB, request: Request, response: Response):
    actor = db.scalar(select(User).filter_by(handle=payload.handle.strip().casefold(), status="active"))
    verify_password(actor, payload.password)
    if hasher.check_needs_rehash(actor.password_hash):
        actor.password_hash = hasher.hash(payload.password)
    logout_session(db, request, response)
    login_session(db, actor, response)
    return me_dict(db, actor)


@router.post("/auth/demo")
def enter_demo(db: DB, request: Request, response: Response):
    if os.getenv("TRACE_SAMPLE") != "1":
        fail(404, "展示账号暂不可用")
    from app.samples import DEMO_ID, campus_signals, demo_available

    actor = db.get(User, DEMO_ID, with_for_update=True)
    if actor is None or not demo_available(db):
        fail(404, "展示账号暂不可用")
    campus_signals(db)
    logout_session(db, request, response)
    login_session(db, actor, response)
    return me_dict(db, actor)


@router.post("/auth/logout", status_code=204)
def logout(db: DB, request: Request, response: Response):
    logout_session(db, request, response)


@router.get("/me")
def me(db: DB, actor: Actor):
    return me_dict(db, actor)


@router.patch("/me")
def update_profile(payload: ProfileInput, request: Request, db: DB, actor: Actor):
    db.refresh(actor, with_for_update=True)
    check_version(actor, request)
    if payload.display_name is not None:
        actor.display_name = payload.display_name.strip() or actor.handle
    if payload.bio is not None:
        actor.bio = payload.bio.strip()
    if payload.timezone:
        try:
            ZoneInfo(payload.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            fail(422, "请选择有效时区")
        actor.timezone = payload.timezone
    if "avatar_id" in payload.model_fields_set and actor.avatar_id != payload.avatar_id:
        from app.media import bind_media

        bind_media(db, actor, [payload.avatar_id] if payload.avatar_id else [], "avatar", actor.id)
        actor.avatar_id = payload.avatar_id
    if payload.interests is not None:
        names = list(dict.fromkeys(s.strip() for s in payload.interests if s.strip()))
        if any(len(s) > 40 for s in names):
            fail(422, "每个兴趣请控制在 40 字以内")
        actor.interests = names
    if payload.settings:
        prefs = payload.settings.model_dump(exclude_unset=True)
        if "default_recipient_ids" in prefs:
            ids = list(dict.fromkeys(prefs["default_recipient_ids"]))
            if not set(ids).issubset({u.id for u in friend_list(db, actor.id)}):
                fail(409, "好友关系已变化，请重新选择")
            prefs["default_recipient_ids"] = ids
        if prefs.get("home_node_id"):
            from app.core import get_place

            get_place(db, prefs["home_node_id"], actor)
        actor.settings = profile_settings({**actor.settings, **prefs})
    db.flush()
    return me_dict(db, actor)


@router.get("/users")
def user_search(
    db: DB, viewer: Viewer, handle: str = "", q: str = "", cursor: str | None = None, limit: int = 20
):
    name = handle.strip().lstrip("@").casefold()
    terms = q.strip().casefold()
    if not name and not terms:
        return page([])
    rows = select(User).where(User.status == "active", ~User.id.in_(blocked_ids(db, viewer)))
    if name:
        rows = rows.where(User.handle == name)
    else:
        rows = rows.where(User.display_name.icontains(terms, autoescape=True))
    users = db.scalars(rows.order_by(User.display_name, User.id))
    return page([public_user(u) for u in users if name or u.settings.get("discoverable")], cursor, limit)


@router.get("/users/{user_id}")
def profile(user_id: str, db: DB, viewer: Viewer):
    hidden = blocked_ids(db, viewer)
    if user_id in hidden:
        fail(404, "暂时无法查看用户资料")
    user = get_user(db, user_id)
    from app.modules.mates import search_mates
    from app.modules.record_engagement import RecordLike, activity_filters

    relationship = relation(db, viewer, user_id)
    viewer_groups = []
    if viewer and relationship.get("is_friend"):
        viewer_groups = db.scalars(
            select(Group.name)
            .join(GroupMember, GroupMember.group_id == Group.id)
            .where(Group.owner_id == viewer.id, GroupMember.user_id == user_id)
            .order_by(Group.name)
        ).all()

    public_records = (Record.author_id == user_id, Record.visibility == "public", Record.share_active)
    record_count, place_count = db.execute(
        select(func.count(Record.id), func.count(Place.id.distinct()))
        .outerjoin(
            Place,
            (Place.id == Record.display_location_id)
            & (Place.kind == "place")
            & (Place.scope == "public")
            & (Place.status == "active"),
        )
        .where(*public_records, Record.status == "active")
    ).one()
    like_count = db.scalar(
        select(func.count(RecordLike.id))
        .select_from(Record)
        .join(RecordLike, RecordLike.record_id == Record.id)
        .join(User, RecordLike.user_id == User.id)
        .where(*public_records, *activity_filters(viewer, hidden))
    )

    return {
        **public_user(user),
        **relationship,
        "viewer_groups": viewer_groups,
        "stats": {"record_count": record_count, "place_count": place_count, "like_count": like_count},
        "interests": user.interests if user.settings.get("show_interests", True) else [],
        "mates": search_mates(db, viewer, author_id=user_id),
    }


@router.get("/me/sessions")
def sessions(db: DB, actor: Actor, request: Request):
    current = token_hash(request.cookies.get(COOKIE, ""))
    rows = db.scalars(
        select(SessionToken)
        .where(SessionToken.user_id == actor.id, SessionToken.expires_at > now())
        .order_by(SessionToken.created_at.desc())
    )
    return {
        "items": [
            {
                "id": r.id,
                "created_at": utc(r.created_at),
                "expires_at": utc(r.expires_at),
                "current": r.token_hash == current,
            }
            for r in rows
        ]
    }


@router.delete("/me/sessions/{session_id}", status_code=204)
def remove_session(session_id: str, db: DB, actor: Actor, request: Request, response: Response):
    session = db.get(SessionToken, session_id)
    if not session or session.user_id != actor.id:
        fail(404, "会话已失效")
    if session.token_hash == token_hash(request.cookies.get(COOKIE, "")):
        response.delete_cookie(COOKIE)
        response.delete_cookie("trace_logged_in")
    db.delete(session)


@router.put("/me/password")
def update_password(payload: PasswordChange, db: DB, actor: Actor, response: Response):
    db.refresh(actor, with_for_update=True)
    verify_password(actor, payload.current_password)
    actor.password_hash = password_hash(payload.new_password)
    db.execute(delete(SessionToken).where(SessionToken.user_id == actor.id))
    login_session(db, actor, response)
    return {"ok": True}


@router.delete("/me", status_code=204)
def delete_account(payload: PasswordState, db: DB, actor: Actor, response: Response):
    from app.modules.capsules import Capsule
    from app.modules.record_engagement import RecordComment, RecordLike
    from app.modules.records import Draft

    verify_password(actor, payload.current_password)
    uid = actor.id
    related = {u.id for u in friend_list(db, uid)}
    for model in (FriendRequest, ContactRequest):
        rows = db.scalars(
            select(model).where(
                model.status == "pending", or_(model.sender_id == uid, model.recipient_id == uid)
            )
        )
        related.update(row.recipient_id if row.sender_id == uid else row.sender_id for row in rows)
    chats = db.scalars(
        select(Conversation).where(
            Conversation.ended_at.is_(None), or_(Conversation.user_low == uid, Conversation.user_high == uid)
        )
    )
    related.update(c.user_high if c.user_low == uid else c.user_low for c in chats)
    for other in sorted(related):
        end_connections(db, uid, other)
    db.execute(
        update(Record)
        .where(Record.author_id == uid, Record.voice_ms.is_not(None))
        .values(voice=None, voice_ms=None)
    )
    for draft in db.scalars(select(Draft).filter_by(owner_id=uid)):
        if draft.payload.get("voice_pcm"):
            draft.payload = {**draft.payload, "voice_pcm": None}
    for model, field in [
        (Capsule, Capsule.owner_id),
        (Capsule, Capsule.sender_id),
        (SessionToken, SessionToken.user_id),
        (ExportJob, ExportJob.user_id),
        (Favorite, Favorite.user_id),
        (RecordLike, RecordLike.user_id),
        (RecordComment, RecordComment.author_id),
        (Subscription, Subscription.user_id),
        (Group, Group.owner_id),
        (Invite, Invite.inviter_id),
    ]:
        db.execute(delete(model).where(field == uid))
    db.execute(delete(Block).where(or_(Block.blocker_id == uid, Block.blocked_id == uid)))
    db.execute(
        delete(Notification).where(or_(Notification.recipient_id == uid, Notification.actor_id == uid))
    )
    actor.display_name = "已注销用户"
    actor.status = "deleted"
    actor.password_hash = ""
    actor.avatar_id = None
    actor.bio = ""
    actor.interests = []
    actor.settings = {}
    response.delete_cookie(COOKIE)
    response.delete_cookie("trace_logged_in")


def job_info(job):
    return {
        "id": job.id,
        "expires_at": job.expires_at,
        "status": "ready",
        "download_url": f"/api/v1/me/exports/{job.id}/download",
    }


@router.post("/me/exports", status_code=201)
def create_export(db: DB, actor: Actor):
    db.execute(delete(ExportJob).where(ExportJob.expires_at <= now()))
    job = ExportJob(user_id=actor.id, expires_at=now() + timedelta(minutes=10))
    db.add(job)
    db.flush()
    return job_info(job)


def current_job(db, job_id, actor):
    job = db.get(ExportJob, job_id)
    if not job or job.user_id != actor.id or utc(job.expires_at) <= now():
        fail(404, "下载已过期，请重新导出")
    return job


@router.get("/me/exports/{job_id}")
def export_status(job_id: str, db: DB, actor: Actor):
    return job_info(current_job(db, job_id, actor))


def stream_zip(file):
    with file:
        while chunk := file.read(128 * 1024):
            yield chunk


@router.get("/me/exports/{job_id}/download")
def download_export(job_id: str, db: DB, actor: Actor):
    from app.media import original_path
    from app.modules.record_engagement import wav_bytes

    current_job(db, job_id, actor)
    archive = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    records = db.scalars(
        select(Record).filter_by(author_id=actor.id, status="active").order_by(Record.occurred_at)
    )
    with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
        documents = []
        for row in records:
            if row.voice_ms and row.voice:
                zipped.writestr(f"voice/{row.id}.wav", wav_bytes(row.voice))
            documents.append(
                {
                    key: getattr(row, key)
                    for key in [
                        "id",
                        "kind",
                        "body",
                        "location_id",
                        "duration_minutes",
                        "topics",
                        "experience",
                        "media_ids",
                        "voice_ms",
                        "timezone",
                    ]
                }
                | {
                    "occurred_at": utc(row.occurred_at).isoformat(),
                    "visibility": row.current_visibility,
                    "display_location_id": row.display_location_id if row.share_active else None,
                    "expires_at": utc(row.expires_at).isoformat() if row.expires_at else None,
                }
            )
        photos = db.scalars(
            select(MediaAsset).where(MediaAsset.owner_id == actor.id, MediaAsset.kind != "temporary")
        )
        for asset in photos:
            path = original_path(db, asset.id)
            if path.is_file():
                zipped.write(path, f"photos/{asset.id}{path.suffix}")
        zipped.writestr("records.json", json.dumps(documents, ensure_ascii=False, indent=2))
    archive.seek(0)
    return StreamingResponse(
        stream_zip(archive),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="trace-export.zip"',
            "Cache-Control": "private, no-store",
        },
    )
