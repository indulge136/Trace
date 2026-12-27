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


def test_pair_replay_and_pinned_shares_obey_display_location_and_revocation(pair):
    from datetime import timedelta

    from app.core import Record, SessionLocal, now

    a, b, c, root, *_ = pair
    me = get(a, "/me")["id"]
    friend = get(b, "/me")["id"]
    city = a.post(API + "/places", json={"name": "晴川", "kind": "city"}).json()["id"]
    pin = a.post(API + "/places", json={
        "name": "南门", "kind": "place", "parent_id": city, "lat": 30.4, "lon": 110.1,
    }).json()["id"]

    def share(client, recipient, at, shown=pin):
        response = client.post(API + "/records", json={
            "visibility": "selected", "body": "路过", "location_id": pin,
            "display_location_id": shown, "recipient_ids": [recipient],
            "occurred_at": at, "share_duration": "2h",
        })
        assert response.status_code == 201, response.text
        return response.json()["id"]

    yesterday = share(a, friend, "2025-04-01T15:59Z", city)
    mine = share(a, friend, "2025-04-01T16:03Z")
    other = share(b, me, "2025-04-01T18:05Z")
    private = a.post(API + "/records", json={"body": "家里"}).json()["id"]
    path = "/pair-days/" + friend
    call(c, path, method="GET", status=404)
    replay = get(a, path)
    assert replay["day"] == "2025-04-02" and replay["previous"] == "2025-04-01"
    assert replay["segments"] == [[mine], [other]]
    assert [m["id"] for m in replay["moments"]] == [mine, other]
    # Only the person who recorded the visit can replay its precise location.
    personal = get(a, path + "?day=2025-04-01")
    assert personal["segments"] == [[yesterday]]
    assert personal["moments"][0]["place_id"] == pin
    assert not personal["moments"][0]["place_shared"]
    assert all(m["place_shared"] for m in replay["moments"])
    earlier = get(b, "/pair-days/" + me + "?day=2025-04-01")
    assert earlier["following"] == "2025-04-02" and earlier["segments"] == []
    point = earlier["moments"][0]
    assert point["id"] == yesterday and point["place_id"] is point["lat"] is None
    call(a, root + "/moments/" + private, {"wanted": True}, "PUT", status=404)
    saved = root + "/moments/" + other
    for client in (a, b):
        call(client, saved, {"wanted": True}, "PUT")
        album = get(client, root + "/map")
        assert [r["id"] for r in album["moments"]] == [other]
        assert len(album["crossings"]) == 1
    assert get(a, path)["moments"][1]["saved"]
    with SessionLocal.begin() as db:
        db.get(Record, other).expires_at = now() - timedelta(seconds=1)
    assert [m["id"] for m in get(a, path)["moments"]] == [mine]
    expired = get(b, "/pair-days/" + me)["moments"][1]
    assert expired["id"] == other and not expired["shared_in_pair"]
    assert not expired["saved"] and expired["expires_at"] is None
    assert not get(b, root + "/map").get("moments")
    assert not get(a, root + "/map").get("crossings")
    call(a, root + "/moments/" + mine, {"wanted": True}, "PUT")
    call(a, "/records/" + mine + "/audience", {"visibility": "private"}, "PUT")
    assert not get(b, root + "/map").get("moments")
    call(a, "/friends/" + friend, method="DELETE", status=204)
    call(b, "/pair-days/" + me, method="GET", status=404)


def test_joint_moment_requires_both_eligible_shares_and_follows_each_revocation(pair):
    a, b, outsider, root, *_ = pair
    me, other = get(a, "/me")["id"], get(b, "/me")["id"]

    def publish(client, recipient, at):
        data = {"body": "在看窗外", "occurred_at": "2025-04-02T" + at + "Z"}
        if recipient:
            data.update(visibility="selected", recipient_ids=[recipient])
        result = client.post(API + "/records", json=data)
        assert result.status_code == 201, result.text
        return result.json()["id"]

    mine = publish(a, other, "08:00")
    later = publish(a, other, "08:30")
    theirs = publish(b, me, "09:00")
    distant = publish(b, me, "09:01")
    private = publish(b, None, "08:01")
    path = root + "/moments/" + mine
    together = {"wanted": True, "paired_with": theirs}
    call(outsider, path, together, "PUT", status=404)
    for invalid, code in [(private, 404), (mine, 422), (later, 422), (distant, 422)]:
        call(a, path, {"wanted": True, "paired_with": invalid}, "PUT", status=code)
    assert not get(b, root + "/map").get("moments")
    call(a, path, {"wanted": True}, "PUT")
    for client in (b, a):
        call(client, path, together, "PUT")
        assert [m["id"] for m in get(client, root + "/map")["moments"]] == [theirs, mine]
    call(b, "/records/" + theirs + "/audience", {"visibility": "private"}, "PUT")
    call(a, path, together, "PUT", status=404)
    assert [m["id"] for m in get(a, root + "/map")["moments"]] == [mine]
    call(a, path, {"wanted": False}, "PUT")
    assert not get(b, root + "/map").get("moments")


def test_pair_calendar_uses_replay_permissions_dates_and_expiry(pair):
    from datetime import timedelta

    from app.core import Record, SessionLocal, now

    a, b, c, *_ = pair
    me, friend = get(a, "/me")["id"], get(b, "/me")["id"]
    own, shared, hidden = upload(a), upload(b), upload(b)
    path = f"/pair-days/{friend}/calendar?since=2025-04-01&until=2025-04-30"
    call(c, path, method="GET", status=404)
    call(a, path.replace("04-30", "05-25"), method="GET", status=422)
    for user, at, photo in [(b, "2025-04-01T15:59Z", hidden), (a, "2025-04-01T16:00Z", own)]:
        call(user, "/records", {"occurred_at": at, "media_ids": [photo]}, status=201)
    grant = b.post(API + "/records", json={
        "occurred_at": "2025-04-01T17:00Z", "media_ids": [shared], "visibility": "selected",
        "recipient_ids": [me], "share_duration": "2h",
    })
    assert grant.status_code == 201
    month = get(a, path)
    assert len(month) == 1 and month[0]["day"] == "2025-04-02"
    assert month[0]["own_count"] == month[0]["friend_count"] == 1
    assert month[0]["own_photo"] == own and month[0]["friend_photo"] == shared
    assert month[0]["expires_at"] and hidden not in str(month)
    assert own not in str(get(b, path.replace(friend, me)))
    with SessionLocal.begin() as db:
        db.get(Record, grant.json()["id"]).expires_at = now() - timedelta(seconds=1)
    day = get(a, path)[0]
    assert day["friend_count"] == 0 and day["friend_photo"] is None
    assert day["own_photo"] == own and day["expires_at"] is None
    call(a, "/friends/" + friend, method="DELETE", status=204)
    call(a, path, method="GET", status=404)


def test_replay_merges_all_my_stops_with_only_the_chosen_friends_grants(pair):
    a, b, c, root, *_ = pair
    friends(a, c)
    me, friend, third = [get(u, "/me")["id"] for u in (a, b, c)]
    place = a.post(API + "/places", json={
        "name": "自家楼下", "kind": "place", "scope": "private", "lat": 30.4, "lon": 110.1,
    }).json()["id"]

    def write(client, at, **options):
        result = client.post(API + "/records", json={"occurred_at": at, "body": at, **options})
        assert result.status_code == 201, result.text
        return result.json()["id"]

    yesterday = write(a, "2025-05-01T15:59Z")
    first = write(a, "2025-05-01T16:00Z", location_id=place)
    message = write(b, "2025-05-02T02:00Z", visibility="selected", recipient_ids=[me])
    write(b, "2025-05-02T03:00Z")
    write(b, "2025-05-02T04:00Z", visibility="public")
    group = write(a, "2025-05-02T05:00Z", visibility="selected", recipient_ids=[friend, third])
    call(c, "/records/" + group + "/reaction", {"kind": "pat"}, "PUT")
    public = write(a, "2025-05-02T06:00Z", visibility="public")
    last = write(a, "2025-05-02T15:59Z", visibility="selected", recipient_ids=[third])
    tomorrow = write(a, "2025-05-02T16:00Z")
    path = "/pair-days/" + friend
    day = get(a, path)
    assert (day["previous"], day["day"], day["following"]) == ("2025-05-01", "2025-05-02", "2025-05-03")
    assert [m["id"] for m in day["moments"]] == [first, message, group, public, last]
    assert [m["shared_in_pair"] for m in day["moments"]] == [False, True, True, False, False]
    assert day["moments"][0]["place_id"] == place
    assert day["moments"][2]["reaction"] is None
    assert get(a, path + "?day=2025-05-01")["moments"][0]["id"] == yesterday
    assert get(a, path + "?day=2025-05-03")["moments"][0]["id"] == tomorrow
    assert get(b, "/pair-days/" + me)["previous"] is None
    assert [m["id"] for m in get(b, "/pair-days/" + me)["moments"] if m["author_id"] == me] == [group]
    other = get(a, "/pair-days/" + third)["moments"]
    assert [m["id"] for m in other] == [first, group, public, last]
    assert other[1]["reaction"] == "pat"
    for record_id in (first, public, last):
        call(a, root + "/moments/" + record_id, {"wanted": True}, "PUT", status=404)


def test_voice_replies_are_private_to_author_and_sender(pair):
    from base64 import b64encode

    a, b, c, *_ = pair
    friends(a, c)
    data = {
        "body": "猫猫", "visibility": "selected",
        "recipient_ids": [get(user, "/me")["id"] for user in (b, c)],
    }
    record = a.post(API + "/records", json=data).json()
    path = API + "/records/" + record["id"]
    thread = path + "/comments"
    for invalid in ("oops", "bad~", b64encode(bytes(480002)).decode()):
        assert b.post(thread, json={"voice_pcm": invalid}).status_code == 422
    frames = b64encode(bytes(32000)).decode()
    reply = b.post(thread, json={"voice_pcm": frames}).json()
    assert reply["voice_ms"] == 1000 and "voice_pcm" not in reply
    url = thread + "/" + reply["id"] + "/voice"
    for user in (a, b):
        audio = user.get(url)
        assert audio.headers["content-type"] == "audio/wav"
        assert audio.content.startswith(b"RIFF") and len(audio.content) == 32044
    assert c.get(url).status_code == 404
    assert not c.get(thread).json()["items"]
    assert a.delete(thread + "/" + reply["id"]).status_code == 204
    assert b.get(url).status_code == 404
    reply = b.post(thread, json={"voice_pcm": frames}).json()
    assert a.put(path + "/audience", json={"visibility": "public"}).is_success
    assert a.get(thread + "/" + reply["id"] + "/voice").status_code == 404
    assert b.post(thread, json={"voice_pcm": frames}).status_code == 422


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


def test_duet_both_must_answer_before_reveal_and_either_can_withdraw(pair):
    a, b, c, root, *_ = pair
    topic = "路上遇到的猫"
    first, other = upload(a), upload(b)
    data = {"prompt": topic, "photo": first, "caption": "悄悄藏在车底"}
    photos = root + "/duets"
    published = call(a, photos, data, key="mine")
    assert call(a, photos, data, key="mine") == published
    url = photos + "/" + published["id"]
    file = API + "/media/" + first
    assert get(a, root + "/map")["duets"][0]["frames"][0]["photo"] == first
    hidden = get(b, root + "/map")["duets"]
    assert hidden[0]["frames"] == [] and hidden[0]["prompt"] == topic
    assert first not in str(hidden) and data["caption"] not in str(hidden)
    notice = get(b, "/notifications?kind=duet")["items"][0]
    assert notice["subject"] == topic and "view=duets" in notice["path"]
    assert a.get(file).is_success
    assert b.get(file).status_code == b.get(file + "?variant=thumb").status_code == 404
    assert c.get(file).status_code == 404
    answer = {"photo": other, "caption": "这只在晒太阳"}
    call(c, url, answer, "PUT", status=404, version=1)
    call(a, url, answer, "PUT", status=403, version=1)
    call(b, url, {"photo": first}, "PUT", version=1, status=422)
    call(b, url, answer, "PUT", status=412, version=3)
    assert b.get(file).status_code == 404
    call(b, url, answer, "PUT", key="return", version=1)
    call(b, url, answer, "PUT", key="return", version=1)
    call(b, url, answer, "PUT", status=409, version=2)
    assert b.get(file).is_success and a.get(API + "/media/" + other).is_success
    assert c.get(file).status_code == 404
    assert get(b, "/notifications?kind=duet")["items"] == []
    assert len(get(a, "/notifications?kind=duet")["items"]) == 1
    assert get(a, root + "/map")["duets"] == get(b, root + "/map")["duets"]
    call(a, url, method="DELETE", status=412, version=1)
    call(b, url, method="DELETE", version=2)
    assert not get(a, root + "/map").get("duets")
    assert not get(a, "/notifications?kind=duet")["items"]
    assert b.get(file).status_code == a.get(API + "/media/" + other).status_code == 404
    own = get(a, "/atlas-archive")[0]
    assert own["photos"] == [first]
    assert get(b, "/atlas-archive")[0]["photos"] == [other]
    archived = API + "/atlas-archive/" + own["id"] + "/" + first
    assert a.get(archived).is_success and b.get(archived).status_code == 404
    call(a, "/atlas-archive/" + own["id"], method="DELETE", version=own["version"])
    assert a.get(archived).status_code == 404
    assert not get(a, "/atlas-archive")


def test_duet_rejection_and_membership_revision(pair):
    a, b, _, root, *_ = pair
    url = root + "/duets"
    shot = upload(a)
    ask = call(a, url, {"prompt": "今天的晚饭", "photo": shot})
    call(b, url + "/" + ask["id"], method="DELETE", version=1)
    assert b.get(API + "/media/" + shot).status_code == 404
    assert not get(b, "/atlas-archive")
    second = upload(b)
    ask = call(b, url, {"prompt": "在看什么书", "photo": second})
    call(a, url + "/" + ask["id"], {"photo": upload(a)}, "PUT", version=1)
    assert a.get(API + "/media/" + second).is_success
    call(b, root + "/membership", method="DELETE", version=get(b, "/atlases")[0]["version"])
    assert a.get(API + "/media/" + second).status_code == 404
    assert not get(b, "/notifications?kind=duet")["items"]
    assert get(b, "/atlas-archive")[0]["photos"] == [second]
    call(a, url, {"prompt": "在看什么书", "photo": upload(a)}, status=404)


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


def test_overlap_requires_new_consent_when_timed_share_expires(pair):
    from datetime import timedelta

    from app.core import Place, Record, SessionLocal, now

    a, b, _, root, *_ = pair
    url = root + "/overlap"
    with SessionLocal.begin() as db:
        db.add(Place(id="park", name="花园", kind="place"))
    data = {"location_id": "park", "body": "散步"}
    timed = a.post(API + "/records", json={
        **data, "display_location_id": "park", "visibility": "public", "share_duration": "30m",
    }).json()
    other = b.post(API + "/records", json=data).json()
    first = {"choices": {timed["id"]: timed["version"]}}
    call(a, url, first, "PUT", version=0)
    call(b, url, {"choices": {other["id"]: other["version"]}}, "PUT", version=0)
    assert get(b, url)["matches"]
    with SessionLocal.begin() as db:
        db.get(Record, timed["id"]).expires_at = now() - timedelta(seconds=1)
    assert not get(b, url)["matches"]
    candidate = get(a, url)["candidates"][0]
    assert candidate["private"] and not candidate["selected"]
    call(a, url, first, "PUT", version=1, status=422)
    fresh = {"choices": {timed["id"]: candidate["version"]}}
    assert call(a, url, fresh, "PUT", version=1)["matches"]


def test_together_wishes_need_a_live_pair_and_explicit_public_place(pair):
    a, b, c, root, *_ = pair
    friends(a, c)
    other = call(a, "/atlases/invitations", {"user_id": get(c, "/me")["id"]})["id"]
    call(c, "/atlases/invitations/" + other + "/accept", version=1)
    aid = root.split("/")[-1]
    members = [get(x, "/me")["id"] for x in (b, c)]
    city = a.post(API + "/places", json={"name": "晴川", "kind": "city"}).json()["id"]
    pin = a.post(API + "/places", json={
        "name": "小书亭", "kind": "place", "parent_id": city, "lat": 30.4, "lon": 110.1,
    }).json()["id"]
    add = {"public_id": pin, "wanted": True}

    def post(shown):
        r = a.post(API + "/records", json={
            "visibility": "selected", "body": "多了一架书", "location_id": pin,
            "display_location_id": shown, "recipient_ids": members,
        })
        assert r.status_code == 201, r.text
        return "/records/" + r.json()["id"]

    for shown in (None, city):
        hidden = post(shown)
        call(b, hidden + "/reaction", {"kind": "together"}, "PUT")
        for viewer in (a, b):
            assert get(viewer, hidden + "/wishes") == []
            call(viewer, hidden + "/wishes/" + aid, add, "PUT", status=404)

    path = post(pin)
    wishes = path + "/wishes"
    save = wishes + "/" + aid
    assert get(b, wishes) == []
    call(b, save, add, "PUT", status=404)
    call(b, path + "/reaction", {"kind": "together"}, "PUT")
    assert get(c, wishes) == []
    assert not get(a, wishes)[0]["partner_wants"]
    assert len(get(b, root + "/map")["places"]) == 1
    call(b, save, {**add, "public_id": city}, "PUT", status=404)
    call(a, wishes + "/" + other, add, "PUT", status=404)
    call(c, save, add, "PUT", status=404)
    call(c, path + "/reaction", {"kind": "together"}, "PUT")
    assert {item["atlas_id"] for item in get(a, wishes)} == {aid, other}
    assert [item["atlas_id"] for item in get(b, wishes)] == [aid]
    for _ in range(2):
        mine = call(b, save, add, "PUT")
        assert mine["wanted"] and not mine["partner_wants"]
    both = call(a, save, add, "PUT")
    assert both["wanted"] and both["partner_wants"] and both["name"] == "小书亭"
    assert both["spot_id"] == mine["spot_id"]
    assert not get(c, wishes)[0]["partner_wants"]
    call(b, save, {**add, "wanted": False}, "PUT")
    assert get(b, wishes)[0]["partner_wants"] and not get(b, wishes)[0]["wanted"]
    call(b, path + "/reaction", {"kind": "seen"}, "PUT")
    assert get(b, wishes) == []
    call(b, save, add, "PUT", status=404)
    call(a, path + "/audience", {"visibility": "private"}, "PUT")
    assert get(c, wishes) == []
    call(c, wishes + "/" + other, add, "PUT", status=404)
    # Withdrawing the original share never adds the private record to the atlas.
    album = get(a, root + "/map")
    assert not album.get("moments") and len(album["places"]) == 2
    saved = next(p for p in album["places"] if p.get("public_id") == pin)
    assert saved["wishes"] == [get(a, "/me")["id"]]
