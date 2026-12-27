from datetime import timedelta

from sqlalchemy import select

from app.core import Record, SessionLocal, now
from app.modules.places.signals import PlaceSignal, cleanup_expired

API = "/api/v1"
SEARCH = API + "/place-signals/search"


def public_stop(user):
    city = user.post(API + "/places", json={"name": "金湖市", "kind": "city"}).json()["id"]
    spot = user.post(API + "/places", json={
        "kind": "place", "name": "老街阅览室", "parent_id": city, "lat": 30, "lon": 114,
    }).json()["id"]
    return city, spot, API + "/places/" + spot + "/signals/seat"


def test_place_signal_confirms_once_and_expires_without_creating_records(make_user, client):
    a, b, c = (make_user(handle) for handle in ("helper_one", "helper_two", "helper_three"))
    _, place, url = public_stop(a)
    assert client.put(url, json={"state": True}).status_code == 401
    first = a.put(url, json={"state": True}).json()
    assert first["count"] == 1 and first["mine"] is True
    assert a.put(url, json={"state": True}).json() == first
    confirmed = b.put(url, json={"state": True, "revision": first["revision"]}).json()
    assert confirmed["count"] == 2
    nearby = {"center": {"lat": 30.006, "lon": 114}, "radius_m": 500}
    assert client.post(SEARCH, json=nearby).json()["items"] == []
    nearby["radius_m"] = 1000
    lookup = client.post(SEARCH, json=nearby).json()
    row = lookup["items"][0]
    assert row["place"]["id"] == place and 650 < row["place"]["distance_m"] < 680
    assert row["mine"] is None and "author_id" not in row
    assert lookup["nearby"] == [row["place"]]
    changed = c.put(url, json={"state": False, "revision": confirmed["revision"]}).json()
    assert not changed["state"] and changed["count"] == 1
    stale = b.put(url, json={"state": True, "revision": confirmed["revision"]})
    assert stale.status_code == 409
    assert a.put(url, json={"state": True, "revision": changed["revision"]}).json()["count"] == 1
    assert not a.put(url, json={"state": None}).json()["state"]
    assert a.put(API + "/blocks/" + c.get(API + "/me").json()["id"]).is_success
    assert a.post(SEARCH, json={"place_id": place}).json()["items"][0]["state"]
    assert not b.post(SEARCH, json={"place_id": place}).json()["items"][0]["state"]
    with SessionLocal.begin() as db:
        assert not db.scalar(select(Record.id))
        for item in db.scalars(select(PlaceSignal)):
            item.observed_at = now() - timedelta(minutes=30)
    assert not client.post(SEARCH, json=nearby).json()["items"]
    assert b.put(url, json={"state": True, "revision": confirmed["revision"]}).status_code == 409
    with SessionLocal.begin() as db:
        cleanup_expired(db)
        assert db.scalar(select(PlaceSignal)) is None


def test_signal_surface_accepts_only_public_landmarks_and_known_states(make_user):
    a = make_user("reporter")
    city, place, url = public_stop(a)
    private = a.post(API + "/places", json={"kind": "place", "scope": "private", "name": "我家"}).json()["id"]
    for pid in (city, private, "missing"):
        assert a.put(url.replace(place, pid), json={"state": True}).status_code == 404
        assert a.post(SEARCH, json={"place_id": pid}).status_code == 404
    assert a.put(url.replace("/seat", "/other"), json={"state": True}).status_code == 422
    assert a.put(url, json={"state": "true"}).status_code == 422
    assert a.put(url, json={"state": True, "lat": 31}).status_code == 422
    assert a.post(SEARCH, json={"center": {"lat": 30, "lon": 114}, "radius_m": 5001}).status_code == 422
    assert a.post(SEARCH, json={}).status_code == 422
