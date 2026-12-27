FROM registry-1.docker.io/library/python:3.12-slim AS build
WORKDIR /srv
COPY packages/server/pyproject.toml packages/server/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 120 uv==0.11.6
RUN --mount=type=cache,target=/root/.cache/uv UV_LINK_MODE=copy UV_HTTP_TIMEOUT=120 UV_HTTP_RETRIES=6 uv sync --frozen --no-dev

FROM registry-1.docker.io/library/python:3.12-slim
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV TRACE_SAMPLE=1
COPY --from=build /srv/.venv /srv/.venv
COPY packages/server/app/ app/
COPY packages/web/src/assets/wuhan.json /srv/wuhan.json
COPY packages/server/migrations/ migrations/
RUN mkdir -p /srv/data && chown 10001:10001 /srv/data
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--forwarded-allow-ips", "*"]
