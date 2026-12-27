from datetime import timedelta
from io import BytesIO
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select

from .core import (
    DATA_DIR,
    DB,
    Actor,
    MediaAsset,
    Record,
    User,
    Viewer,
    blocked,
    fail,
    now,
    receipt,
    uid,
)

router = APIRouter(tags=["图片"])
MAX_BYTES = 12 * 1024 * 1024


def path_for(asset: MediaAsset, thumb=False) -> Path:
    name = asset.storage_key + (".thumb" if thumb else "") + ".webp"
    return DATA_DIR / "images" / name[:2] / name


def original_path(db, asset_id: str) -> Path:
    asset = db.get(MediaAsset, asset_id)
    if not asset:
        fail(404, "图片不存在")
    return path_for(asset)


def save_image(db, owner_id: str, data: bytes) -> MediaAsset:
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as raw:
            if raw.width * raw.height > 32_000_000:
                fail(413, "图片像素超限，请选择较小图片")
            image = ImageOps.exif_transpose(raw).convert("RGB")
            image.info.clear()
    except (UnidentifiedImageError, ValueError, OSError, Image.DecompressionBombError):
        fail(422, "请上传有效的 JPEG、PNG 或 WebP 图片")
    image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    asset = MediaAsset(storage_key=uid(), owner_id=owner_id, width=image.width, height=image.height)
    path_for(asset).parent.mkdir(parents=True, exist_ok=True)
    image.save(path_for(asset), format="WEBP", quality=88)
    image.thumbnail((600, 600), Image.Resampling.LANCZOS)
    image.save(path_for(asset, True), format="WEBP", quality=82)
    db.add(asset)
    db.flush()
    return asset


def bind_media(db, actor, ids: list[str], kind: str, target_id: str, *, draft_id: str | None = None):
    if len(set(ids)) != len(ids) or len(ids) > 9:
        fail(422, "图片重复或数量超过限制")
    for item in db.scalars(select(MediaAsset).filter_by(kind=kind, target_id=target_id).with_for_update()):
        if item.id not in ids:
            item.kind, item.target_id = "temporary", None
    for key in ids:
        asset = db.get(MediaAsset, key, with_for_update=True)
        if not asset or asset.owner_id != actor.id:
            fail(422, "图片不可用，请重新选择")
        same_target = asset.kind == kind and asset.target_id == target_id
        publishing = draft_id is not None and asset.kind == "draft" and asset.target_id == draft_id
        if asset.kind != "temporary" and not same_target and not publishing:
            fail(409, "请重新上传这张已使用的图片")
        asset.kind, asset.target_id = kind, target_id


def allowed(db, asset, viewer):
    if asset.kind == "duet":
        from app.modules.atlas.duets import media_allowed
        return media_allowed(db, asset, viewer)
    if asset.kind == "atlas":
        from app.modules.atlas.access import media_allowed
        return media_allowed(db, asset, viewer)
    if asset.kind == "visit":
        from app.modules.visits.service import media_allowed
        return media_allowed(db, asset, viewer)
    user_id = viewer.id if viewer else None
    if blocked(db, asset.owner_id, user_id):
        return False
    owner = db.get(User, asset.owner_id)
    if not owner or owner.status != "active":
        return False
    if asset.kind == "avatar":
        return owner.avatar_id == asset.id
    if asset.kind == "record":
        from app.modules.records import can_read

        obj = db.get(Record, asset.target_id)
        return obj and asset.id in obj.media_ids and can_read(db, obj, viewer)
    if asset.kind == "record_comment":
        from app.modules.record_engagement import RecordComment
        from app.modules.records import can_read

        comment = db.get(RecordComment, asset.target_id)
        if not comment or comment.status != "active" or asset.id not in comment.media_ids:
            return False
        record = db.get(Record, comment.record_id)
        return (
            record
            and record.current_visibility == comment.visibility == "selected"
            and user_id in (record.author_id, comment.author_id)
            and can_read(db, record, viewer)
        )
    if asset.kind in ("question", "answer"):
        from app.modules.places import Answer, Question

        target = db.get(Question if asset.kind == "question" else Answer, asset.target_id)
        if not target or target.status != "active" or asset.id not in target.media_ids:
            return False
        q = target if asset.kind == "question" else db.get(Question, target.question_id)
        return (
            q
            and q.status == "active"
            and db.get(User, q.asker_id).status == "active"
            and not blocked(db, user_id, q.asker_id)
        )
    return asset.owner_id == user_id and asset.kind in ("draft", "temporary")


@router.post("/media", status_code=201)
def upload(file: UploadFile, db: DB, actor: Actor, request: Request):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        fail(413, "单张图片最大 12 MB")
    import hashlib

    ticket = receipt(db, actor, request, {"hash": hashlib.sha256(data).hexdigest()})
    if ticket and ticket.resource_id:
        obj = db.get(MediaAsset, ticket.resource_id)
        if obj is None:
            fail(404, "图片已删除")
    else:
        obj = save_image(db, actor.id, data)
        if ticket:
            ticket.resource_id = obj.id
    return {"id": obj.id, "width": obj.width, "height": obj.height}


@router.get("/media/{id}")
def read_image(id: str, db: DB, viewer: Viewer, variant: Literal["thumb", "original"] = "original"):
    asset = db.get(MediaAsset, id)
    if not asset or not allowed(db, asset, viewer):
        fail(404, "图片不存在")
    path = path_for(asset, variant == "thumb")
    if not path.is_file():
        fail(404, "图片不存在")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, no-store"})


@router.delete("/media/{id}", status_code=204)
def remove(id: str, db: DB, actor: Actor):
    asset = db.get(MediaAsset, id, with_for_update=True)
    if not asset or asset.owner_id != actor.id or asset.kind != "temporary":
        fail(404, "找不到可删除的图片")
    db.delete(asset)
    db.commit()
    for thumb in (True, False):
        path_for(asset, thumb).unlink(missing_ok=True)
    return Response(status_code=204)


def cleanup(db):
    assets = list(
        db.scalars(
            select(MediaAsset)
            .where(MediaAsset.kind == "temporary", MediaAsset.updated_at < now() - timedelta(days=2))
            .with_for_update(skip_locked=True)
        )
    )
    for item in assets:
        db.delete(item)
    db.commit()
    for item in assets:
        for thumb in (True, False):
            path_for(item, thumb).unlink(missing_ok=True)
