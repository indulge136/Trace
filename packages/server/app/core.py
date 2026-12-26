"""Shared persistence, identity and access primitives for Trace."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from collections.abc import Generator
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Annotated, NoReturn
from uuid import uuid4

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    UniqueConstraint,
    create_engine,
    event,
    or_,
    select,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATA_DIR = Path(os.getenv("TRACE_DATA_DIR", "data")).resolve()
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR.as_posix()}/trace.db")
COOKIE = "trace_session"


def uid() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(UTC)


def utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def fail(status: int, message: str, code: str = "INVALID") -> NoReturn:
    raise HTTPException(status, detail={"message": message, "code": code})


class Base(DeclarativeBase):
    pass


class Entity:
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    version: Mapped[int] = mapped_column(default=1)


class User(Entity, Base):
    __tablename__ = "users"
    handle: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    password_hash: Mapped[str]
    avatar_id: Mapped[str | None]
    bio: Mapped[str] = mapped_column(default="")
    timezone: Mapped[str] = mapped_column(default="Asia/Shanghai")
    role: Mapped[str] = mapped_column(default="user")
    status: Mapped[str] = mapped_column(default="active")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    interests: Mapped[list] = mapped_column(JSON, default=list)


class SessionToken(Entity, Base):
    __tablename__ = "sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Friendship(Entity, Base):
    __tablename__ = "friendships"
    __table_args__ = (UniqueConstraint("user_low", "user_high"),)
    user_low: Mapped[str] = mapped_column(ForeignKey("users.id"))
    user_high: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)


class Block(Entity, Base):
    __tablename__ = "blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id"),)
    blocker_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    blocked_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)


class Notification(Entity, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_inbox", "recipient_id", "read_at", "created_at"),)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str]
    target_id: Mapped[str]
    text: Mapped[str]
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Favorite(Entity, Base):
    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "target_id"),
        Index("ix_favorites_target", "kind", "target_id"),
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str]
    target_id: Mapped[str]


class Subscription(Entity, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("user_id", "node_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    node_id: Mapped[str] = mapped_column(ForeignKey("places.id"), index=True)


class Place(Entity, Base):
    __tablename__ = "places"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)
    name: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("places.id"), index=True)
    scope: Mapped[str] = mapped_column(default="public")
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(default="")
    lat: Mapped[float | None]
    lon: Mapped[float | None]
    status: Mapped[str] = mapped_column(default="active")
    merged_into: Mapped[str | None]
    provider: Mapped[str | None]
    external_id: Mapped[str | None]


class Record(Entity, Base):
    __tablename__ = "records"
    __table_args__ = (
        Index("ix_records_area", "visibility", "display_location_id", "occurred_at"),
        Index("ix_records_author", "author_id", "occurred_at"),
    )
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(default="")
    kind: Mapped[str] = mapped_column(default="note")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    timezone: Mapped[str] = mapped_column(default="Asia/Shanghai")
    location_id: Mapped[str | None] = mapped_column(ForeignKey("places.id"))
    display_location_id: Mapped[str | None] = mapped_column(ForeignKey("places.id"))
    visibility: Mapped[str] = mapped_column(default="private")
    share_duration: Mapped[str | None]
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int | None]
    voice: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    voice_ms: Mapped[int | None]
    media_ids: Mapped[list] = mapped_column(JSON, default=list)
    topics: Mapped[list] = mapped_column(JSON, default=list)
    experience: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="active")

    @hybrid_property
    def share_active(self):
        """Gate both direct reads and bulk queries without relying on a cleanup worker."""
        return self.expires_at is None or utc(self.expires_at) > now()

    @share_active.inplace.expression
    @classmethod
    def _active_clause(cls):
        return or_(cls.expires_at.is_(None), cls.expires_at > now())

    @property
    def current_visibility(self):
        return self.visibility if self.share_active else "private"


class MediaAsset(Entity, Base):
    __tablename__ = "media_assets"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    storage_key: Mapped[str] = mapped_column(unique=True)
    mime: Mapped[str] = mapped_column(default="image/webp")
    width: Mapped[int]
    height: Mapped[int]
    kind: Mapped[str] = mapped_column(default="temporary")
    target_id: Mapped[str | None] = mapped_column(index=True)


class WriteReceipt(Entity, Base):
    __tablename__ = "write_receipts"
    __table_args__ = (UniqueConstraint("actor_id", "operation", "key"),)
    actor_id: Mapped[str]
    operation: Mapped[str]
    key: Mapped[str]
    fingerprint: Mapped[str]
    resource_id: Mapped[str | None]


def receipt(db: Session, actor: User, request: Request, payload: dict) -> WriteReceipt | None:
    """Keep the idempotency record in the same transaction as the write."""
    key = request.headers.get("Idempotency-Key")
    if not key:
        return None
    if len(key) > 128:
        fail(422, "请求标识过长")
    operation = request.method + " " + request.url.path
    digest = token_hash(json.dumps(payload, sort_keys=True, default=str))
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text

        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": actor.id + operation + key}
        )
    values = dict(actor_id=actor.id, operation=operation, key=key)
    item = db.scalar(select(WriteReceipt).filter_by(**values))
    if item and item.fingerprint != digest:
        fail(409, "该请求标识已经用于其他内容", "KEY_REUSED")
    if item is None:
        item = WriteReceipt(**values, fingerprint=digest)
        db.add(item)
        db.flush()
    return item


def check_version(obj, request: Request) -> None:
    expected = request.headers.get("if-match")
    if expected and expected.strip('"') != str(obj.version):
        raise HTTPException(
            412, {"message": "内容已更新，请刷新后重试", "code": "STALE", "current_version": obj.version}
        )
    obj.version += 1


def make_engine(url: str):
    options = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=options, pool_pre_ping=True)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def sqlite_config(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

    return engine


engine = make_engine(DATABASE_URL)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db(request: Request) -> Generator[Session, None, None]:
    with SessionLocal() as db:
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield db
        db.commit()


DB = Annotated[Session, Depends(get_db, scope="function")]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login_session(db: Session, user: User, response: Response) -> None:
    token = secrets.token_urlsafe(40)
    db.add(SessionToken(user_id=user.id, token_hash=token_hash(token), expires_at=now() + timedelta(days=30)))
    response.set_cookie(
        COOKIE,
        token,
        max_age=30 * 86400,
        httponly=True,
        secure=os.getenv("TRACE_SECURE_COOKIE") == "1",
        samesite="lax",
    )
    response.set_cookie(
        "trace_logged_in",
        "1",
        max_age=30 * 86400,
        secure=os.getenv("TRACE_SECURE_COOKIE") == "1",
        samesite="lax",
    )


def logout_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        db.query(SessionToken).filter_by(token_hash=token_hash(token)).delete()
    response.delete_cookie(COOKIE)
    response.delete_cookie("trace_logged_in")


def current_viewer(request: Request, db: DB) -> User | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return db.scalar(
        select(User)
        .join(SessionToken)
        .where(
            User.status == "active",
            SessionToken.token_hash == token_hash(token),
            SessionToken.expires_at > now(),
        )
    )


Viewer = Annotated[User | None, Depends(current_viewer, scope="function")]


def require_user(viewer: Viewer) -> User:
    if not viewer:
        fail(401, "登录后继续", "LOGIN_REQUIRED")
    return viewer


Actor = Annotated[User, Depends(require_user, scope="function")]


def get_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if not user or user.status != "active":
        fail(404, "用户不存在")
    return user


def public_user(u: User) -> dict:
    return dict(id=u.id, handle=u.handle, display_name=u.display_name, avatar_id=u.avatar_id, bio=u.bio)


def blocked_ids(db, viewer: User | None) -> set[str]:
    if not viewer:
        return set()
    key = viewer.id
    rows = db.execute(
        select(Block.blocker_id, Block.blocked_id).where(
            or_(Block.blocker_id == key, Block.blocked_id == key)
        )
    )
    return {b if a == key else a for a, b in rows}


def blocked(db, a_id, b_id) -> bool:
    if not a_id or not b_id or a_id == b_id:
        return False
    return bool(
        db.scalar(
            select(Block.id).where(
                or_(
                    (Block.blocker_id == a_id) & (Block.blocked_id == b_id),
                    (Block.blocker_id == b_id) & (Block.blocked_id == a_id),
                )
            )
        )
    )


def is_friend(db, a_id: str, b_id: str) -> bool:
    low, high = sorted([a_id, b_id])
    return db.scalar(select(Friendship.id).filter_by(user_low=low, user_high=high)) is not None


def notify(db, recipient_id, actor_id, kind, target_id, text):
    if recipient_id == actor_id or blocked(db, recipient_id, actor_id):
        return
    recipient = db.get(User, recipient_id)
    if recipient and recipient.status == "active" and kind not in (recipient.settings or {}).get("muted", []):
        db.add(
            Notification(
                recipient_id=recipient_id, actor_id=actor_id, kind=kind, target_id=target_id, text=text
            )
        )


def place_dict(p: Place | None) -> dict | None:
    if not p:
        return None
    return {
        k: getattr(p, k)
        for k in (
            "id",
            "name",
            "kind",
            "parent_id",
            "scope",
            "description",
            "lat",
            "lon",
            "aliases",
            "version",
        )
    }


def get_place(db, id: str, viewer: User | None = None) -> Place:
    visited = set()
    while id and id not in visited:
        visited.add(id)
        place = db.get(Place, id)
        if not place or (place.scope != "public" and (not viewer or place.owner_id != viewer.id)):
            break
        if place.status == "active":
            return place
        if place.status != "merged":
            break
        id = place.merged_into
    fail(404, "地点不可用")


def ancestor_ids(db, id) -> set[str]:
    ids = set()
    while id and id not in ids:
        p = db.get(Place, id)
        if not p:
            break
        ids.add(id)
        id = p.parent_id
    return ids


def descendant_ids(db, id) -> set[str]:
    tree = select(Place.id).where(Place.id == id).cte("tree", recursive=True)
    tree = tree.union(select(Place.id).join(tree, Place.parent_id == tree.c.id))
    return set(db.scalars(select(tree.c.id)))


def distance_m(lat1, lon1, lat2, lon2) -> float:
    a, b = radians(lat1), radians(lat2)
    h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(lon2 - lon1) / 2) ** 2
    return 12742000 * asin(min(1, sqrt(h)))


# Bind cursors to the current URL and session without exposing filters or account data.
page_context = ContextVar("page_context", default="")


def row_key(item):
    if isinstance(item, dict):
        key = item.get("id") or item.get("node_id")
    else:
        key = item.id
    return token_hash(str(key))[:24]


def page(items: list, cursor=None, limit: int = 20, *, filters=None, key=row_key) -> dict:
    context = token_hash(page_context.get() + json.dumps(filters, default=str, sort_keys=True))[:20]
    offset = 0
    if cursor:
        try:
            signature, rank, anchor = cursor.split(".")
            if signature == context:
                rank = int(rank)
                if rank < 1:
                    raise ValueError
                # Re-locate the last returned row if an earlier row was inserted or removed.
                if rank <= len(items) and key(items[rank - 1]) == anchor:
                    offset = rank
                else:
                    offset = next((i + 1 for i, item in enumerate(items) if key(item) == anchor), 0)
        except ValueError:
            fail(422, "分页游标无效")
    end = offset + max(1, min(limit, 100))
    next_cursor = f"{context}.{end}.{key(items[end - 1])}" if end < len(items) else None
    return {"items": items[offset:end], "next_cursor": next_cursor}
