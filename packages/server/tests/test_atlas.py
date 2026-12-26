from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

API = "/api/v1"


def call(client, path, data=None, method="POST", status=200, version=None, key=None):
    headers = {"Idempotency-Key": key or str(uuid4())}
    if version is not None:
        headers["If-Match"] = str(version)
    r = client.request(method, API + path, json=data, headers=headers)
    assert r.status_code == status, (path, r.text[:500])
    return r.json() if status == 200 else None


def get(c, path):
    return call(c, path, method="GET")


def friends(a, b):
    req = a.post(
        API + "/friend-requests", json={"target_user_id": get(b, "/me")["id"]}
    ).json()
    call(b, "/friend-requests/" + req["id"] + "/status", {"status": "accepted"}, "PUT")


def upload(c):
    data = BytesIO()
    Image.new("RGB", (12, 12), "red").save(data, "PNG")
    return c.post(
        API + "/media", files={"file": ("test.png", data.getvalue(), "image/png")}
    ).json()["id"]


@pytest.fixture
def pair(make_user):
    a, b, c = [make_user(x) for x in ("atlas_a", "atlas_b", "atlas_c")]
    friends(a, b)
    invite = call(a, "/atlases/invitations", {"user_id": get(b, "/me")["id"]})
    root = "/atlases/" + invite["id"]
    call(b, "/atlases/invitations/" + invite["id"] + "/accept", version=1)
    place = call(
        a,
        root + "/places",
        {"name": "听涛长廊", "city": "武汉", "lat": 30.55, "lon": 114.32},
    )["id"]
    trip = call(
        a,
        root + "/trips",
        {"title": "武汉", "start": "2025-04-01", "end": "2025-04-03"},
    )["id"]
    return a, b, c, root, place, "/atlas-trips/" + trip


def test_invitation_requires_consent(make_user):
    a, b = make_user("inviter"), make_user("invited")
    data = {"user_id": get(b, "/me")["id"]}
    call(a, "/atlases/invitations", data, status=404)
    friends(a, b)
    invite = call(a, "/atlases/invitations", data)
    root = "/atlases/" + invite["id"]
    call(a, root + "/map", method="GET", status=404)
    call(a, "/atlases/invitations/" + invite["id"] + "/accept", status=404, version=1)
    call(b, root + "/membership", method="DELETE", version=1)
    assert get(a, "/atlases") == []


def test_wishes_history_and_revisit(pair):
    a, b, c, root, place, trip = pair
    call(b, root + "/places/" + place + "/interest", {"wanted": True}, "PUT")
    assert len(get(a, root + "/map")["places"][0]["wishes"]) == 2
    plan = call(a, trip + "/plans", {"place_id": place, "day": "2025-04-01"})["id"]
    bookshop = call(b, root + "/places", {"name": "旧书店"})["id"]
    stop = call(
        b, trip + "/stops", {"place_id": bookshop, "at": "2025-04-01T05:00:00Z"}
    )["id"]
    call(
        a,
        "/atlas-plans/" + plan,
        {
            "status": "missed",
            "decision": "keep",
            "reason": "雨天",
            "alternative_id": stop,
        },
        "PATCH",
        version=1,
    )
    call(a, trip + "/finish", {}, version=1)
    later = (
        "/atlas-trips/"
        + call(
            b,
            root + "/trips",
            {"title": "重游", "start": "2025-07-12", "end": "2025-07-13"},
        )["id"]
    )
    call(
        a,
        later + "/plans",
        {"day": "2025-07-12", "place_id": bookshop, "source_id": plan},
        status=422,
    )
    next_plan = call(
        a, later + "/plans", {"day": "2025-07-12", "place_id": place, "source_id": plan}
    )["id"]
    data = {"plan_id": next_plan, "place_id": place, "at": "2025-07-11T16:30:00Z"}
    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(lambda p: call(p, later + "/stops", data)["id"], [a, b]))
    assert ids[0] == ids[1]
    old = get(a, trip + "/book")
    assert old["plans"][0]["later_stop_id"] == ids[0]
    assert old["plans"][0]["status"] == "missed" and len(old["stops"]) == 1
    assert get(a, later + "/book")["stops"][0]["day"] == "2025-07-12"
    call(a, later + "/stops", dict(data, plan_id=None), status=409)
    call(a, later + "/stops", dict(data, plan_id=None, another=True))
    assert len(get(a, later + "/book")["stops"]) == 2
    call(a, "/atlas-stops/" + ids[0], method="DELETE", version=1)
    assert get(a, trip + "/book")["plans"][0]["later_stop_id"] is None
    call(c, trip + "/book", method="GET", status=404)
    call(c, later + "/stops", data, status=404)


def test_private_photos_and_revocation(pair):
    a, b, c, root, place, trip = pair
    sid = call(a, trip + "/stops", {"place_id": place, "at": "2025-04-02T10:00:00Z"})[
        "id"
    ]
    path = "/atlas-stops/" + sid
    photos = [upload(a) for _ in range(3)]
    mine = {"photos": photos, "pick": photos[0], "caption": "我选的"}
    call(b, path + "/mine", mine, "PUT", 422, 0)
    call(a, path + "/mine", mine, "PUT", version=0)
    call(a, path + "/mine", mine, "PUT", 412, 0)
    theirs = [upload(b) for _ in range(3)]
    call(b, path + "/mine", {"photos": theirs, "pick": theirs[0]}, "PUT", version=0)
    call(a, trip + "/finish", {"cover": photos[0]}, version=1)
    assert len(get(a, trip + "/book")["stops"][0]["entries"]) == 2
    call(a, path, method="DELETE", version=1, status=409)
    for variant in ("thumb", "original"):
        url = API + "/media/" + photos[0] + "?variant=" + variant
        assert b.get(url).status_code == 200
        assert c.get(url).status_code == 404
    call(a, path + "/mine", {"photos": photos[1:]}, "PUT", version=1)
    assert b.get(url).status_code == 404
    assert get(a, trip + "/book")["cover"] != photos[0]
    call(a, "/friends/" + get(b, "/me")["id"], method="DELETE", status=204)
    friends(a, b)
    call(a, root + "/map", method="GET", status=404)
    assert b.get(API + "/media/" + photos[1]).status_code == 404
    entry = get(a, "/atlas-archive")[0]
    assert entry["photos"] == photos[1:]
    archived = API + "/atlas-archive/" + entry["id"] + "/" + photos[1]
    assert a.get(archived).status_code == 200
    assert b.get(archived).status_code == 404
    call(a, "/atlas-archive/" + entry["id"], method="DELETE", version=entry["version"])
    assert a.get(archived).status_code == 404


def test_order_move_and_finish(pair):
    a, b, _, root, place, trip = pair
    call(a, trip + "/finish", {}, version=1, status=422)
    day = "2025-04-02"
    ids = []
    for _ in range(3):
        ids.append(call(a, trip + "/plans", {"place_id": place, "day": day})["id"])
    order = {"day": day, "ids": ids[::-1], "versions": [1, 1, 1]}
    call(a, trip + "/order", order, "PUT")
    call(b, trip + "/order", order, "PUT", 412)
    assert [p["id"] for p in get(b, trip + "/book")["plans"]] == ids[::-1]
    call(a, trip, {"title": "更改", "start": day, "end": day}, "PATCH", version=1)
    call(b, trip + "/stops", {"place_id": place, "at": "2025-04-01T04:00Z"}, status=422)
    data = {"place_id": place, "at": "2025-04-02T04:00Z", "plan_id": ids[0]}
    sid = call(a, trip + "/stops", data, key="test")["id"]
    assert call(a, trip + "/stops", data, key="test")["id"] == sid
    later = call(a, trip + "/stops", {**data, "plan_id": None, "another": True})["id"]
    pic = upload(a)
    call(
        a,
        "/atlas-stops/" + sid + "/mine",
        {"photos": [pic], "pick": pic},
        "PUT",
        version=0,
    )
    call(
        a,
        "/atlas-stops/" + sid + "/move",
        {"photos": [pic], "target_id": later, "target_version": 0},
        version=1,
    )
    call(a, trip + "/finish", {"cover": pic, "keep": {ids[1]: 2}}, version=2)
    book = get(b, trip + "/book")
    assert book["finished"] and book["cover"] == pic
    assert [p["status"] for p in book["plans"]] == ["pending", "missed", "visited"]
    assert book["stops"][1]["entries"][0]["photos"] == [pic]
    call(b, root + "/membership", method="DELETE", version=2)
    assert b.get(API + "/media/" + pic).status_code == 404
    assert get(a, "/atlas-archive")[0]["photos"] == [pic]


def test_scopes_block_and_private_locations(pair):
    from app.core import Place, SessionLocal

    a, b, c, root, place, trip = pair
    aid = get(a, "/me")["id"]
    bid = get(b, "/me")["id"]
    with SessionLocal.begin() as db:
        db.add(
            Place(
                id="mine",
                name="我的私密地点",
                scope="private",
                owner_id=aid,
                kind="place",
            )
        )
    call(a, root + "/places", {"public_id": "mine"}, status=404)
    friends(a, c)
    other = call(c, "/atlases/invitations", {"user_id": aid})["id"]
    call(a, "/atlases/invitations/" + other + "/accept", version=1)
    second = "/atlases/" + other
    assert get(c, second + "/map") == {"trips": [], "places": []}
    other_place = call(c, second + "/places", {"name": "仅另一册可见"})["id"]
    call(a, trip + "/plans", {"day": "2025-04-01", "place_id": other_place}, status=404)
    sid = call(a, trip + "/stops", {"place_id": place, "at": "2025-04-01T05:00:00Z"})[
        "id"
    ]
    photo = upload(a)
    call(a, "/atlas-stops/" + sid + "/mine", {"photos": [photo]}, "PUT", version=0)
    assert c.get(API + "/media/" + photo).status_code == 404
    call(b, second + "/map", method="GET", status=404)
    call(a, "/blocks/" + bid, method="PUT")
    for user in (a, b):
        call(user, root + "/map", method="GET", status=404)
    assert get(a, second + "/map")["places"][0]["id"] == other_place


def test_sample_atlas_keeps_books(monkeypatch):
    from app.core import SessionLocal, User
    from app.modules.atlas.models import Atlas
    from app.modules.atlas.samples import DEMO_ATLAS, seed
    from app.modules.atlas.views import snapshot
    from app.samples import populate

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with SessionLocal.begin() as db:
        populate(db)
        partner = db.query(User).filter_by(handle="linwan").one()
        assert partner.display_name == "肥小丸"
        # Upgraded demos may have a handle suffix and an edited nickname.
        partner.handle = "linwan_2"
        partner.display_name = "改过的昵称"
        seed(db)
        assert db.get(Atlas, DEMO_ATLAS).recipient_id == partner.id
        first = snapshot(db, DEMO_ATLAS)
        assert len(first.trips) == 3
        assert any(p.later_stop_id for t in first.trips for p in t.plans)
    with SessionLocal.begin() as db:
        seed(db)
        assert first == snapshot(db, DEMO_ATLAS)
        from app.modules.atlas.overlap import result
        from app.modules.atlas.models import OverlapGrant
        from app.samples import DEMO_ID

        atlas = db.get(Atlas, DEMO_ATLAS)
        initial = result(db, atlas, DEMO_ID)
        assert initial.partner_enabled and not initial.matches
        picked = next(c for c in initial.candidates if c.name == "新华路街角面包房")
        db.add(OverlapGrant(atlas_id=atlas.id, user_id=DEMO_ID, choices={picked.id: picked.version}))
        db.flush()
        assert result(db, atlas, DEMO_ID).matches[0].name == picked.name


def test_overlap_explicit_choices_revocation_and_privacy(pair):
    from app.core import Place, SessionLocal

    a, b, c, root, _, _ = pair
    url = root + "/overlap"
    aid = get(a, "/me")["id"]
    with SessionLocal.begin() as db:
        db.add_all([
            Place(id="park", name="同一座公园", kind="place"),
            Place(id="coffee", name="另一家咖啡", kind="place"),
            Place(id="secret", name="家", kind="place", scope="private", owner_id=aid),
        ])

    def record(client, site, day):
        r = client.post(API + "/records", json={
            "location_id": site, "body": "绝不共享我的正文",
            "occurred_at": "2024-01-" + day + "T20:00:00Z", "timezone": "Asia/Shanghai",
        })
        assert r.status_code == 201
        return r.json()["id"]

    ra, rb = record(a, "park", "01"), record(b, "park", "08")
    private = record(a, "secret", "04")
    extra = record(a, "coffee", "09")
    assert private not in str(get(a, url))
    call(c, url, method="GET", status=404)
    for bad in (private, rb):
        call(a, url, {"choices": {bad: 1}}, "PUT", status=422, version=0)
    left = {"choices": {ra: 1, extra: 1}}
    right = {"choices": {rb: 1}}
    assert not call(a, url, left, "PUT", version=0)["matches"]
    assert "另一家咖啡" not in str(get(b, url))
    both = call(b, url, right, "PUT", version=0)
    assert len(both["matches"]) == 1
    m = both["matches"][0]
    assert m["mine"] == "2024-01-09" and m["theirs"] == "2024-01-02"
    assert ra not in str(both) and "绝不共享" not in str(both) and extra not in str(both)
    call(a, url, method="DELETE", version=1)
    assert not get(b, url)["matches"]
    call(a, url, left, "PUT", version=1, status=412)
    assert call(a, url, left, "PUT", version=2)["matches"]
    call(b, "/records/" + rb, {"body": "已更新"}, "PATCH", version=1)
    assert not get(a, url)["matches"]
    call(b, url, right, "PUT", status=422, version=1)
    call(b, url, {"choices": {rb: 2}}, "PUT", version=1)
    assert get(a, url)["matches"]
    call(b, "/records/" + rb, method="DELETE", status=204)
    assert not get(a, url)["matches"]
    call(a, root + "/membership", method="DELETE", version=2)
    call(a, url, method="GET", status=404)
