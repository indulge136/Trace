import asyncio
import json
import logging
import os
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app import media
from app.core import COOKIE, DATA_DIR, DB, SessionLocal, page_context, token_hash, uid
from app.modules import life, maps, mates, places, record_engagement, records, relays, social
from app.modules.capsules import cleanup_expired as cleanup_letters, router as capsule_router
from app.modules.health import router as health_router
from app.modules.atlas.router import router as atlas_router
from app.modules.visits.router import router as visits_router
from app.modules.visits import preview
from app.modules.visits.service import enabled as visits_enabled


def maintenance():
    with SessionLocal.begin() as db:
        cleanup_letters(db)
        places.signals.cleanup_expired(db)
    with SessionLocal() as db:
        media.cleanup(db)


async def worker():
    while True:
        await asyncio.sleep(3600)
        try:
            await asyncio.to_thread(maintenance)
        except Exception as exc:
            logging.getLogger("uvicorn.error").error("Scheduled cleanup failed (%s)", type(exc).__name__)


@asynccontextmanager
async def lifespan(app):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if os.getenv("TRACE_TESTING") != "1":
        if os.getenv("TRACE_MIGRATED") != "1":
            from app.migrate import upgrade

            upgrade()
        if os.getenv("TRACE_SAMPLE") == "1":
            from app.samples import demo_available, populate

            with SessionLocal.begin() as db:
                populate(db)
                demo = demo_available(db)
                from app.modules.atlas.samples import seed as seed_atlas
                seed_atlas(db)
                if visits_enabled():
                    from app.modules.visits.samples import seed
                    seed(db)
            if visits_enabled() and demo:
                await asyncio.to_thread(preview.load)
    task = asyncio.create_task(worker())
    yield
    task.cancel()
    preview.locations.clear()
    await asyncio.gather(task, return_exceptions=True)


app = FastAPI(
    title="Trace API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    swagger_ui_oauth2_redirect_url=None,
    openapi_url="/api/openapi.json",
)
for router in (
    health_router,
    maps.router,
    visits_router,
    social.router,
    places.router,
    mates.router,
    records.router,
    relays.router,
    life.router,
    capsule_router,
    record_engagement.router,
    media.router,
    atlas_router,
):
    app.include_router(router, prefix="/api/v1")


# AMap JSAPI requires a top-level service host. Keep the versioned route for older clients.
app.add_api_route("/_AMapService/v3/log/init", maps.init_map, methods=["GET"], include_in_schema=False)


@app.get("/api/v1/config")
def config(db: DB):
    tile_url = os.getenv("TRACE_TILE_URL", "default")
    sample = os.getenv("TRACE_SAMPLE") == "1"
    demo_enabled = False
    nearby_demo = None
    if sample:
        from app.samples import campus_center, demo_available

        demo_enabled = demo_available(db)
        if demo_enabled:
            nearby_demo = campus_center(db)
    return {
        "testing": os.getenv("TRACE_E2E") == "1",
        "max_images": 9,
        "max_image_bytes": media.MAX_BYTES,
        "sample": sample,
        "demo_enabled": demo_enabled,
        "nearby_demo": nearby_demo,
        "amap_key": maps.js_key(),
        "amap_services": maps.online(),
        "visit_example": preview.example() if demo_enabled else None,
        "visits_enabled": visits_enabled(),
        "tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png" if tile_url == "default" else tile_url,
    }


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    data = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return JSONResponse(
        {"code": "HTTP_" + str(exc.status_code), "request_id": request.state.request_id, **data},
        status_code=exc.status_code,
    )


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        {
            "message": "数据已变化或项目重复，请刷新后再试",
            "code": "CONFLICT",
            "request_id": request.state.request_id,
        },
        status_code=409,
    )


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    first = exc.errors()[0]
    return JSONResponse(
        {
            "message": "请检查输入：" + first["msg"].removeprefix("Value error, "),
            "code": "VALIDATION",
            "request_id": request.state.request_id,
            "field": ".".join(map(str, first["loc"][1:])),
        },
        status_code=422,
    )


attempts = defaultdict(deque)


def throttled(identity, kind, limit):
    t = monotonic()
    if len(attempts) > 10000:
        for key, values in list(attempts.items()):
            if not values or values[-1] <= t - 60:
                del attempts[key]
    bucket = attempts[(identity, kind)]
    while bucket and bucket[0] <= t - 60:
        bucket.popleft()
    if len(bucket) >= limit:
        return True
    bucket.append(t)
    return False


def check_source(request, session):
    origin = request.headers.get("origin")
    try:
        foreign = origin and urlsplit(origin).netloc != request.headers.get("host")
    except ValueError:
        foreign = True
    if foreign or request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse(
            {
                "code": "FORBIDDEN",
                "message": "请求来源与当前站点不一致",
                "request_id": request.state.request_id,
            },
            403,
        )
    if os.getenv("TRACE_TESTING") != "1":
        auth = request.url.path.startswith("/api/v1/auth/")
        host = request.client.host if request.client else "local"
        if throttled(host, auth, 30 if auth else 900) or (
            session and throttled(session, auth, 25 if auth else 300)
        ):
            return JSONResponse(
                {
                    "code": "THROTTLED",
                    "message": "操作过于频繁，请稍后再试",
                    "request_id": request.state.request_id,
                },
                429,
            )


@app.middleware("http")
async def api_limits(request: Request, call_next):
    if not request.url.path.startswith(("/api/", "/_AMapService/")):
        return await call_next(request)
    started = monotonic()
    request.state.request_id = uid()
    session = token_hash(request.cookies[COOKIE]) if COOKIE in request.cookies else ""
    params = sorted((k, v) for k, v in request.query_params.multi_items() if k not in ("cursor", "limit"))
    token = page_context.set(json.dumps([session, request.url.path, params]))
    try:
        response = None
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            response = check_source(request, session)
        if response is None:
            response = await call_next(request)
    finally:
        page_context.reset(token)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Request-ID"] = request.state.request_id
    route = getattr(request.scope.get("route"), "path", "unknown")
    logging.getLogger("uvicorn.error").info(
        "%s %s %s %d %.1fms",
        request.state.request_id,
        request.method,
        route,
        response.status_code,
        1000 * (monotonic() - started),
    )
    return response


web_root = Path(__file__).resolve().parents[2] / "web" / "dist"
if (web_root / "assets").is_dir():
    # Some Windows installations register JavaScript as text/plain.
    import mimetypes
    mimetypes.add_type("text/javascript", ".js")
    app.mount("/assets", StaticFiles(directory=web_root / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        if path in {"photo-share.js", "trace.webmanifest", "trace.svg"}:
            return FileResponse(web_root / path)
        return FileResponse(web_root / "index.html")
