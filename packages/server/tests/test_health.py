import asyncio
import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import app


def test_health():
    async def request_health():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/api/v1/health")

    response = asyncio.run(request_health())
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_public_contract_matches_app():
    contract = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"
    assert json.loads(contract.read_text(encoding="utf-8")) == app.openapi()
