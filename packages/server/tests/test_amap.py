from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from app.core import Place, SessionLocal
from app.modules import maps


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(maps, "_windows", {})
    monkeypatch.setenv("TRACE_MAP_PROVIDER", "amap")
    monkeypatch.setenv("TRACE_VISITS_MODE", "demo")
    monkeypatch.setenv("AMAP_JS_KEY", "1" * 32)
    monkeypatch.setenv("AMAP_WEB_SERVICE_KEY", "2" * 32)
    monkeypatch.setenv("AMAP_SECURITY_CODE", "3" * 32)
    with TemporaryDirectory(dir=maps.DATA_DIR) as root:
        monkeypatch.setattr(maps, "DATA_DIR", Path(root))
        yield


def test_map_config(client, enabled, monkeypatch):
    config = client.get("/api/v1/config")
    assert config.json()["amap_key"] == "1" * 32
    assert "2" * 32 not in config.text and "3" * 32 not in config.text
    monkeypatch.delenv("AMAP_SECURITY_CODE")
    assert not client.get("/api/v1/config").json()["amap_key"]
    assert client.post("/api/v1/maps/search", json={"q": "广场"}).status_code == 503


@pytest.mark.parametrize("path", ["/_AMapService/v3/log/init", "/api/v1/_AMapService/v3/log/init"])
def test_bootstrap_uses_server_secret(client, enabled, monkeypatch, path):
    def fetch(path, params):
        assert path == "v3/log/init"
        assert params["jscode"] == "3" * 32
        return b'cb({"status":"1"})'

    monkeypatch.setattr(maps, "fetch", fetch)
    args = {"key": "1" * 32, "callback": "cb"}
    assert client.get(path, params={**args, "key": "wrong"}).status_code == 403
    assert (
        client.get(
            path, params=args, headers={"Sec-Fetch-Site": "cross-site"}
        ).status_code
        == 403
    )
    result = client.get(path, params=args)
    assert result.status_code == 200 and "3" * 32 not in result.text


def test_map_lookup(client, enabled, monkeypatch):
    def lookup(path, **args):
        assert path == "v5/place/around"
        assert args["location"].startswith("114.2954")
        return {
            "pois": [
                {
                    "id": "abc",
                    "name": "书店",
                    "location": "114.295425,30.577561",
                    "address": [],
                }
            ]
        }

    monkeypatch.setattr(maps, "request_amap", lookup)
    point = {"lat": 30.58, "lon": 114.29}
    resp = client.post("/api/v1/maps/search", json={"q": "书店", "center": point})
    item = resp.json()["items"][0]
    assert item["lat"] == pytest.approx(point["lat"], abs=0.00001)
    assert item["lon"] == pytest.approx(point["lon"], abs=0.00001)
    assert item["name"] == "书店"
    with SessionLocal() as db:
        assert not db.query(Place).count()


def test_online_route(client, enabled, monkeypatch):
    def route(path, **args):
        assert path == "v5/direction/bicycling"
        return {
            "route": {
                "paths": [
                    {
                        "distance": "923",
                        "cost": {"duration": "340"},
                        "steps": [
                            {"polyline": "114.295425,30.577561;114.30,30.58"},
                            {"polyline": "114.30,30.58;114.31,30.59"},
                        ],
                    }
                ]
            }
        }

    monkeypatch.setattr(maps, "request_amap", route)
    data = {
        "start_point": {"lat": 30.58, "lon": 114.29},
        "end_point": {"lat": 30.592, "lon": 114.305},
        "mode": "bicycling",
    }
    result = client.post("/api/v1/visits/route", json=data).json()
    assert result["source"] == "amap"
    assert result["length_m"] == 923 and result["duration_s"] == 340
    assert len(result["path"]) == 3
    assert (
        client.post(
            "/api/v1/visits/route", json={**data, "start_id": "private"}
        ).status_code
        == 422
    )
    monkeypatch.setattr(maps, "request_amap", lambda *a, **kw: {})
    assert client.post("/api/v1/visits/route", json=data).status_code == 503


def test_geocode_and_detail(client, enabled, monkeypatch):
    with SessionLocal.begin() as db:
        db.add(
            Place(
                id="shop",
                kind="place",
                name="书店",
                provider="amap",
                external_id="B001",
            )
        )

    def lookup(path, **args):
        if path == "v3/geocode/geo":
            return {"geocodes": [{"location": "114.295425,30.577561"}]}
        assert path == "v5/place/detail" and args["id"] == "B001"
        return {"pois": [{"id": "B001", "business": {"opentime_today": "9-17"}}]}

    monkeypatch.setattr(maps, "request_amap", lookup)
    assert client.post("/api/v1/maps/geocode", json={"address": "武汉书店"}).json()[
        "lat"
    ] == pytest.approx(30.58)
    assert client.get("/api/v1/places/shop").json()["amap_linked"]
    assert client.post("/api/v1/maps/places/shop").json()["hours"] == "9-17"


def test_persisted_budget(client, enabled, monkeypatch):
    monkeypatch.setenv("AMAP_SEARCH_BUDGET", "1")
    monkeypatch.setattr(maps, "fetch", lambda *a, **kw: b'{"status":"1","pois":[]}')
    assert client.post("/api/v1/maps/search", json={"q": "公园"}).status_code == 200
    maps._windows.clear()
    assert client.post("/api/v1/maps/search", json={"q": "公园"}).status_code == 429


def test_quota_and_invalid_response(client, enabled, monkeypatch):
    monkeypatch.setattr(
        maps, "fetch", lambda *a, **kw: b'{"status":"0","infocode":"10003"}'
    )
    assert client.post("/api/v1/maps/search", json={"q": "公园"}).status_code == 429
    monkeypatch.setattr(maps, "fetch", lambda *a, **kw: b"not json")
    assert client.post("/api/v1/maps/search", json={"q": "公园"}).status_code == 503


def test_public_amap_place_uses_verified_coordinates(make_user, enabled, monkeypatch):
    client = make_user()
    body = dict(
        kind="place",
        name="测试书店",
        provider="amap",
        external_id="B001",
        lat=12,
        lon=13,
    )
    monkeypatch.setattr(
        maps,
        "request_amap",
        lambda *a, **kw: {
            "pois": [
                {"id": "B001", "name": "测试书店", "location": "114.295425,30.577561"},
            ]
        },
    )
    result = client.post("/api/v1/places", json=body)
    assert result.status_code == 201
    assert result.json()["lat"] == pytest.approx(30.58, abs=0.00001)
    assert result.json()["amap_linked"]
    assert (
        client.post("/api/v1/places", json={**body, "external_id": "B002"}).status_code
        == 422
    )


def test_preview_locations_are_scoped_and_batched(enabled, monkeypatch):
    from app.modules.visits import preview

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    requests = []

    def lookup(path, **args):
        ids = args["id"].split("|")
        assert path == "v5/place/detail" and 1 <= len(ids) <= 10
        requests.append(ids)
        return {
            "pois": [
                dict(
                    id=k,
                    name="剧场",
                    cityname="武汉市",
                    location="114.295425,30.577561",
                )
                for k in reversed(ids)
            ]
        }

    monkeypatch.setattr(maps, "request_amap", lookup)
    monkeypatch.setattr(preview, "locations", {})
    preview.load()
    assert len(requests) == 3
    assert len(preview.locations) == 23
    assert preview.locations["observer-visit-preview-15"]["lat"] == pytest.approx(
        30.58, abs=0.00001
    )
    monkeypatch.setattr(maps, "request_amap", lambda *a, **kw: maps.fail(503, "下线"))
    preview.load()
    assert not preview.locations
