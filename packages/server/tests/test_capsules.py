from datetime import timedelta

import pytest
from app.core import Notification, Place, SessionLocal, User, now
from app.modules.capsules import Capsule, cleanup_expired
from sqlalchemy import select

URL = "/api/v1/me/capsules"
SENT = URL + "/sent"
NOTICES = "/api/v1/notifications?kind=capsule"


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


def befriend(a, b):
    uid = b.get("/api/v1/me").json()["id"]
    req = a.post("/api/v1/friend-requests", json={"target_user_id": uid}).json()
    assert b.put(f"/api/v1/friend-requests/{req['id']}/status", json={"status": "accepted"}).is_success
    return uid


def test_delivery_waits_for_consent_and_never_exposes_progress(pair, make_user):
    a, b = pair
    other = make_user("outsider")
    data = {"recipient_id": b.get("/api/v1/me").json()["id"], "place_id": "river", "letter": "别忘了抬头看"}
    assert a.post(SENT, json=data).status_code == 403
    befriend(a, b)
    assert a.post(SENT, json={**data, "place_id": "home"}).status_code == 404
    assert a.post(SENT, json={**data, "unlock_at": now().isoformat()}).status_code == 422
    assert a.post(SENT, json={**data, "days": 5}).status_code == 422
    key = {"Idempotency-Key": "a-place-letter"}
    sent = a.post(SENT, json=data, headers=key)
    assert sent.status_code == 201, sent.text
    stamp = sent.json()
    assert set(stamp) == {"id", "recipient", "place_id", "place_name", "created_at", "expires_at"}
    assert a.post(SENT, json=data, headers=key).json() == stamp
    assert a.post(SENT, json={**data, "letter": "改信"}, headers=key).status_code == 409
    assert a.get(URL).json() == b.get(SENT).json() == []
    path = URL + "/" + stamp["id"]
    notices = b.get(NOTICES).json()["items"]
    assert len(notices) == 1 and notices[0]["path"] == "/me/capsules?letter=" + stamp["id"]
    assert data["letter"] not in str(notices) and "江滩" not in str(notices)
    assert data["letter"] not in b.get(URL).text
    for client in (a, other):
        assert client.post(path + "/accept").status_code == client.post(path + "/open").status_code == 404
        assert client.delete(path).status_code == 404
    assert b.delete(SENT + "/" + stamp["id"]).status_code == 404

    payload = {"location_id": "river", "body": "独自跑步"}
    before = b.post("/api/v1/records", json=payload).json()
    with SessionLocal() as db:
        assert db.get(Capsule, stamp["id"]).returned_at is None
    assert b.post(path + "/open").status_code == 409
    consent = b.post(path + "/accept").json()
    assert consent["accepted_at"] and not consent["ready"]
    assert b.post(path + "/accept").json() == consent
    assert b.get(NOTICES).json()["unread_count"] == 0
    assert a.get(SENT).json() == [stamp]
    assert b.patch("/api/v1/records/" + before["id"], json={"body": "改了旧足迹"}).is_success
    old_time = (now() - timedelta(days=1)).isoformat()
    assert b.post("/api/v1/records", json={**payload, "occurred_at": old_time}).is_success
    assert a.post("/api/v1/records", json=payload).is_success
    assert b.post(path + "/open").status_code == 409
    private = b.post("/api/v1/records", json=payload).json()
    assert a.get("/api/v1/records/" + private["id"]).status_code == 404
    assert b.get(URL + "?place_id=river").json()[0]["ready"]
    assert b.post(path + "/open").json() == {"letter": data["letter"]}
    assert a.get(SENT).json() == [stamp] and a.get(NOTICES).json()["items"] == []
    assert a.post(SENT, json=data, headers=key).json() == stamp
    assert a.delete(SENT + "/" + stamp["id"]).status_code == 204
    assert b.post(path + "/open").status_code == 404
    assert a.post(SENT, json=data, headers=key).status_code == 404
    assert b.get(URL).json() == b.get(NOTICES).json()["items"] == []


def test_silent_decline_and_expiry(pair, monkeypatch):
    a, b = pair
    data = {"recipient_id": befriend(a, b), "place_id": "river", "letter": "留在这里", "days": 7}
    sent = a.post(SENT, json=data).json()
    path = URL + "/" + sent["id"]
    assert b.delete(path).status_code == 204
    assert b.get(URL).json() == b.get(NOTICES).json()["items"] == []
    assert b.post(path + "/accept").status_code == 404
    assert a.get(SENT).json() == [sent]
    with SessionLocal() as db:
        assert db.get(Capsule, sent["id"]).letter == ""
    assert a.delete(SENT + "/" + sent["id"]).status_code == 204
    fresh = a.post(SENT, json=data).json()
    path = URL + "/" + fresh["id"]
    assert b.post(path + "/accept").is_success
    assert b.post("/api/v1/records", json={"location_id": "river"}).is_success
    assert b.post(path + "/open").is_success
    future = now() + timedelta(days=7)
    monkeypatch.setattr("app.modules.capsules.now", lambda: future)
    assert a.get(SENT).json() == b.get(URL).json() == b.get(NOTICES).json()["items"] == []
    assert b.post(path + "/open").status_code == 404
    with SessionLocal.begin() as db:
        cleanup_expired(db)
        assert db.get(Capsule, fresh["id"]) is None
        assert not db.scalar(select(Notification).filter_by(kind="capsule"))


@pytest.mark.parametrize("action", ["unfriend", "block", "delete_account"])
def test_disconnect_reclaims_letters_in_both_directions(pair, action):
    a, b = pair
    a_id = a.get("/api/v1/me").json()["id"]
    b_id = befriend(a, b)
    data = {"place_id": "river", "letter": "散步"}
    personal = a.post(URL, json=data).json()
    sent = a.post(SENT, json={**data, "recipient_id": b_id}).json()
    other = b.post(SENT, json={**data, "recipient_id": a_id}).json()
    if action == "unfriend":
        assert a.delete("/api/v1/friends/" + b_id).is_success
        befriend(a, b)
    elif action == "block":
        assert b.put("/api/v1/blocks/" + a_id).is_success
    else:
        assert b.request("DELETE", "/api/v1/me", json={"current_password": "Trace-Test1234"}).is_success
    assert a.get(URL).json() == [personal]
    assert a.get(SENT).json() == a.get(NOTICES).json()["items"] == []
    with SessionLocal() as db:
        for entry in (sent, other):
            assert db.get(Capsule, entry["id"]) is None
