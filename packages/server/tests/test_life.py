from datetime import timedelta

from app.core import Record, SessionLocal, now


API = "/api/v1"


def test_private_journal_pagination_and_local_days(client, make_user):
    owner, partner = make_user("photographer"), make_user("listener")
    partner_id = partner.get(API + "/me").json()["id"]

    def create(path, **payload):
        result = owner.post(API + path, json=payload)
        assert result.is_success, result.text
        return result.json()

    req = create("/friend-requests", target_user_id=partner_id)
    assert partner.put(f"{API}/friend-requests/{req['id']}/status", json={"status": "accepted"}).is_success
    city = create("/places", name="长沙", kind="city")
    area = create("/places", name="岳麓区", kind="area", parent_id=city["id"])
    place = create("/places", name="操场", kind="place", parent_id=area["id"], lat=28.2, lon=112.94)
    shared = create(
        "/records", visibility="selected", recipient_ids=[partner_id], location_id=place["id"],
        display_location_id=area["id"], body="跑步", share_duration="2h", timezone="Asia/Shanghai",
        occurred_at="2024-02-28T18:32:00Z",
    )
    stop = create(
        "/records/stops", lat=28.18, lon=112.97, name="安静的小店", timezone="Asia/Shanghai",
        arrived_at="2024-02-29T10:11:00Z", departed_at="2024-02-29T11:11:00Z",
    )
    assert client.get(API + "/me/life").status_code == 401
    assert not partner.get(API + "/me/life").json()["items"]
    page = owner.get(API + "/me/life?limit=1").json()
    other = owner.get(API + "/me/life", params={"after": page["after"], "limit": 1}).json()
    assert not other["after"]
    rows = {row["id"]: row for row in [*page["items"], *other["items"]]}
    assert rows[stop["id"]]["duration_minutes"] == 60
    assert rows[stop["id"]]["place"]["name"] == "安静的小店"
    moment = rows[shared["id"]]
    assert moment["occurred_at"].startswith("2024-02-29T02:32")
    assert moment["place"]["city"] == "长沙" and moment["place"]["area"] == "岳麓区"
    assert moment["place"]["id"] == place["id"]
    assert moment["shared_with"] == {partner_id: "listener"}
    exact = owner.get(API + "/me/life", params={"place_id": place["id"]}).json()
    assert exact == {"items": [moment], "after": None}
    assert not owner.get(API + "/me/life", params={"place_id": area["id"]}).json()["items"]
    assert not partner.get(API + "/me/life", params={"place_id": place["id"]}).json()["items"]
    with SessionLocal.begin() as db:
        db.get(Record, shared["id"]).expires_at = now() - timedelta(minutes=1)
    assert owner.delete(API + "/records/" + stop["id"]).is_success
    private_id = rows[stop["id"]]["place"]["id"]
    assert not owner.get(API + "/me/life", params={"place_id": private_id}).json()["items"]
    latest = owner.get(API + "/me/life").json()["items"]
    assert len(latest) == 1 and not latest[0]["shared_with"]
