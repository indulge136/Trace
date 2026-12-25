FROM python:3.12-slim AS build
WORKDIR /srv
COPY packages/server/pyproject.toml packages/server/uv.lock ./
RUN pip install --no-cache-dir uv==0.14.0 && uv sync --frozen --no-dev --no-cache

FROM python:3.12-slim
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=build /srv/.venv /srv/.venv
COPY packages/server/app/ app/
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
