from fastapi import FastAPI

from app.modules.health import router as health_router

app = FastAPI(
    title="Trace API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    swagger_ui_oauth2_redirect_url=None,
    openapi_url="/api/openapi.json",
)
app.include_router(health_router, prefix="/api/v1")
