from datetime import timedelta

import pytest
from app.core import Place, SessionLocal, User, now
from sqlalchemy import select

URL = "/api/v1/me/capsules"


@pytest.fixture
def pair(make_user):
    a, b = make_user("writer"), make_user("reader")
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User).filter_by(handle="writer"))
        db.add_all([Place(id="river", kind="place", name="江滩"),
                    Place(id="home", kind="place", name="家", owner_id=owner.id, scope="private")])
    return a, b


def test_sealed_until_date_and_owner_only(pair, monkeypatch):
    a, b = pair
    future = now() + timedelta(days=1)
    data = {"place_id": "home", "letter": "写给明年的我", "unlock_at": future.isoformat()}
    assert b.post(URL, json=data).status_code == 404
    assert a.post(URL, json={**data, "unlock_at": now().isoformat()}).status_code == 422
    r = a.post(URL, json=data, headers={"Idempotency-Key": "test"})
    assert r.status_code == 201, r.text
    assert data["letter"] not in r.text and data["letter"] not in a.get(URL).text
    assert a.post(URL, json=data, headers={"Idempotency-Key": "test"}).json() == r.json()
    path = URL + "/" + r.json()["id"]
    assert b.get(URL).json() == []
    assert b.delete(path).status_code == b.post(path + "/open").status_code == 404
    assert a.post(path + "/open").status_code == 409
    monkeypatch.setattr("app.modules.capsules.now", lambda: future)
    assert a.get(URL).json()[0]["ready"]
    assert a.post(path + "/open").json()["letter"] == data["letter"]
    assert a.get(URL).json()[0]["opened_at"]
    assert a.delete(path).status_code == 204
    assert a.post(path + "/open").status_code == 404


def test_return_requires_new_own_record_at_same_place(pair):
    a, b = pair
    record = {"location_id": "river", "body": "江滩散步"}
    assert a.post("/api/v1/records", json=record).is_success
    r = a.post(URL, json={"place_id": "river", "letter": "你还会来吗？"})
    assert r.status_code == 201, r.text
    path = URL + "/" + r.json()["id"] + "/open"
    assert b.post("/api/v1/records", json=record).is_success
    assert a.post("/api/v1/records", json={**record, "location_id": "home"}).is_success
    old = (now() - timedelta(days=2)).isoformat()
    assert a.post("/api/v1/records", json={**record, "occurred_at": old}).is_success
    assert a.post(path).status_code == 409
    assert a.post("/api/v1/records", json=record).is_success
    assert a.get(URL).json()[0]["ready"]
    assert a.post(path).json()["letter"] == "你还会来吗？"
