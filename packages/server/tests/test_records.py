from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo
from zipfile import ZipFile

from PIL import Image

from app.core import Record, SessionLocal, User, now

API = "/api/v1"


def create(client, path, **data):
    response = client.post(API + path, json=data)
    assert response.is_success, response.text
    return response.json()


def connect(a, b):
    uid = b.get(API + "/me").json()["id"]
    invite = create(a, "/friend-requests", target_user_id=uid)
    assert b.put(f"{API}/friend-requests/{invite['id']}/status", json={"status": "accepted"}).is_success
    return uid


def photo(a, name="pic"):
    data = BytesIO()
    exif = Image.Exif()
    exif[270] = "private description"
    Image.new("RGB", (740, 350), "red").save(data, format="JPEG", exif=exif)

    def submit():
        return a.post(
            API + "/media",
            files={"file": ("photo.jpg", data.getvalue(), "image/jpeg")},
            headers={"Idempotency-Key": name},
        ).json()["id"]

    mid = submit()
    assert submit() == mid
    return mid


def test_projection_reactions_and_revoked_media(client, make_user):
    owner, friend, other = [make_user(h) for h in ("camper", "driver", "guest")]
    a = owner.get(API + "/me").json()["id"]
    b = connect(owner, friend)
    c = connect(owner, other)
    mid = photo(owner)
    area = create(owner, "/places", name="天文台区", kind="city", point={"lat": 30, "lon": 110})
    point = create(
        owner, "/places", name="瞭望亭", kind="place", parent_id=area["id"], point={"lat": 30.1, "lon": 110.1}
    )
    data = dict(
        body="星座观测",
        visibility="selected",
        location_id=point["id"],
        display_location_id=area["id"],
        recipient_ids=[b, b],
        media_ids=[mid],
        occurred_at="2024-09-01T20:59:00Z",
        timezone="Asia/Shanghai",
    )
    key = {"Idempotency-Key": "same-request"}
    saved = owner.post(API + "/records", json=data, headers=key).json()
    assert saved["recipient_ids"] == [b] and saved["place"]["id"] == point["id"]
    assert owner.post(API + "/records", json=data, headers=key).json()["id"] == saved["id"]
    assert owner.post(API + "/records", json={**data, "body": "变更"}, headers=key).status_code == 409
    url = API + "/records/" + saved["id"]
    item = friend.get(url).json()
    assert item["place"]["id"] == area["id"] and "lat" not in item["place"]
    assert "recipient_ids" not in item and point["id"] not in str(item)
    assert item["occurred_at"].startswith("2024-09-02T04:59")
    day = friend.get(
        API + "/records/day", params={"scope": "inbox", "author_id": a, "date": "2024-09-02"}
    ).json()
    assert day == {"items": [item], "segments": []}
    assert not friend.get(API + "/records?scope=inbox&q=瞭望亭").json()["items"]
    assert not owner.get(API + "/search?scope=records&q=星座").json()["items"]
    urls = [API + "/media/" + mid, API + "/media/" + mid + "?variant=thumb"]
    for image_url in urls:
        result = friend.get(image_url)
        assert "no-store" in result.headers["cache-control"]
        assert not Image.open(BytesIO(result.content)).getexif()
        for visitor in (client, other):
            assert visitor.get(url).status_code == visitor.get(image_url).status_code == 404
    assert other.put(url + "/reaction", json={"kind": "like"}).status_code == 404
    assert friend.put(url + "/reaction", json={"kind": "like"}).is_success
    assert owner.put(url + "/audience", json={"recipient_ids": [b, c]}).is_success
    assert friend.get(url).json()["my_reaction"] == "like"
    assert other.get(url).json()["my_reaction"] is None
    assert owner.put(url + "/audience", json={"recipient_ids": [c]}).is_success
    assert friend.get(url).status_code == 404
    assert all(friend.get(u).status_code == 404 for u in urls)
    assert owner.put(url + "/audience", json={"recipient_ids": [b, c]}).is_success
    assert friend.get(url).json()["my_reaction"] is None
    public = owner.patch(url, json={"visibility": "public"}).json()
    assert public["recipients"] == []
    projection = owner.get(API + "/records?scope=public").json()["items"][0]
    assert projection == client.get(url).json() and projection["occurred_at"] == "2024-09-02"
    assert point["id"] not in str(projection)
    assert owner.put(url + "/audience", json={"visibility": "private"}).is_success
    for visitor in (client, friend, other):
        assert all(visitor.get(u).status_code == 404 for u in [url, *urls])


def test_voice_draft_access_retries_expiry_and_deletion(client, make_user):
    author, friend = make_user("voicenote"), make_user("voicefriend")
    uid = connect(author, friend)
    pcm = b64encode(bytes(16000)).decode()
    for invalid in ("invalid!", "AA==", pcm + "AA==", "A" * 640004):
        assert author.post(API + "/records", json={"voice_pcm": invalid}).status_code == 422
    draft = create(author, "/record-drafts", payload={"voice_pcm": pcm})
    path = API + "/record-drafts/" + draft["id"]
    assert draft["has_voice"] and "voice_pcm" not in draft["payload"]
    assert friend.get(path + "/voice").status_code == 404
    audio = author.get(path + "/voice").content
    assert audio.startswith(b"RIFF") and len(audio) == 16044
    assert author.patch(path, json={"payload": {}}).json()["has_voice"]
    key = {"Idempotency-Key": "voice-publish"}
    saved = author.post(path + "/publish", headers=key).json()
    assert author.post(path + "/publish", headers=key).json()["id"] == saved["id"]
    assert author.get(path + "/voice").status_code == 404
    assert saved["voice_ms"] == 500 and "voice_pcm" not in saved
    detail = API + "/records/" + saved["id"]
    clip = detail + "/voice"
    assert client.get(clip).status_code == friend.get(clip).status_code == 404
    assert author.patch(detail, json={"body": "街上的声音"}).json()["voice_ms"] == 500
    assert author.put(detail + "/audience", json={"visibility": "selected", "recipient_ids": [uid]}).is_success
    assert friend.get(clip).content == audio and client.get(clip).status_code == 404
    assert author.patch(detail, json={"visibility": "public", "share_duration": "2h"}).is_success
    assert client.get(clip).content == audio
    with SessionLocal.begin() as db:
        db.get(Record, saved["id"]).expires_at = now() - timedelta(seconds=1)
    assert friend.get(clip).status_code == client.get(clip).status_code == 404
    assert author.get(clip).content == audio
    archive = author.get(author.post(API + "/me/exports").json()["download_url"])
    assert ZipFile(BytesIO(archive.content)).read(f"voice/{saved['id']}.wav") == audio
    assert author.patch(detail, json={"voice_pcm": None}).json()["voice_ms"] is None
    assert author.get(clip).status_code == 404
    assert author.patch(detail, json={"voice_pcm": pcm}).is_success
    assert author.delete(detail).is_success and author.get(clip).status_code == 404
    with SessionLocal() as db:
        assert db.get(Record, saved["id"]).voice is None


def test_media_inputs_and_review_zero_values(make_user):
    a, b = make_user("a10"), make_user("b20")
    assert a.post(API + "/media", files={"file": ("x.png", b"broken", "image/png")}).status_code == 422
    for data in ({}, {"body": "  "}, {"kind": "review", "body": "需要地点"}, {"media_ids": [photo(b)]}):
        assert a.post(API + "/records", json=data).status_code == 422
    x, y = photo(a), photo(a, "second")
    item = create(a, "/records", media_ids=[y, x])
    assert item["media_ids"] == [y, x] and item["visibility"] == "private" and item["place"] is None
    area = create(a, "/places", name="西郊", kind="city")
    review = create(
        a,
        "/records",
        kind="review",
        body="免费",
        location_id=area["id"],
        experience={"wait_min": 0, "cost_minor": 0},
    )
    assert review["experience"]["wait_min"] == review["experience"]["cost_minor"] == 0
    assert (
        a.patch(API + "/records/" + review["id"], json={"body": "无需预约"}).json()["occurred_at"]
        == review["occurred_at"]
    )
    assert a.delete(API + "/records/" + item["id"]).is_success
    assert a.get(API + "/records/" + item["id"]).status_code == 404


def test_draft_keeps_published_version_and_owns_only_new_images(make_user, client):
    a = make_user("studio")
    first, second = photo(a), photo(a, "second")
    source = create(a, "/records", body="发布版", media_ids=[first], visibility="public")
    url = API + "/records/" + source["id"]
    draft = create(
        a,
        "/record-drafts",
        source_record_id=source["id"],
        base_version=source["version"],
        payload={"body": "草稿版", "visibility": "public"},
        media_ids=[first, second],
    )
    edit = API + "/record-drafts/" + draft["id"]
    assert client.get(url).json()["body"] == "发布版"
    assert client.get(API + "/media/" + second).status_code == 404
    assert a.post(API + "/records", json={"media_ids": [second]}).status_code == 409
    assert a.patch(url, headers={"If-Match": "1"}, json={"body": "另一台设备"}).is_success
    assert a.post(edit + "/publish").status_code == 412
    assert a.get(edit).json()["payload"]["body"] == "草稿版"
    assert a.delete(edit).is_success
    assert client.get(API + "/media/" + first).is_success
    assert client.get(url).json()["body"] == "另一台设备"
    new = create(a, "/record-drafts", payload={"body": "新建"}, media_ids=[second])
    publish = API + "/record-drafts/" + new["id"] + "/publish"
    headers = {"Idempotency-Key": "publish-draft", "If-Match": "1"}
    saved = a.post(publish, headers=headers).json()
    assert a.post(publish, headers=headers).json() == saved
    assert saved["media_ids"] == [second] and not a.get(API + "/record-drafts").json()["items"]


def test_daily_route_separates_cities_after_access_checks(make_user):
    owner, friend = make_user("rose"), make_user("tulip")
    target = connect(owner, friend)
    author = owner.get(API + "/me").json()["id"]
    points = []
    for n in range(2):
        city = create(owner, "/places", kind="city", name=f"城市{n}")
        points.append(
            create(
                owner,
                "/places",
                kind="place",
                name="球场",
                parent_id=city["id"],
                point={"lat": 31 + n, "lon": 112 + n},
            )["id"]
        )
    records = []
    for i, location in enumerate([points[0], points[1], None, points[0], points[1]]):
        share = (
            {}
            if i == 1
            else dict(visibility="selected", recipient_ids=[target], display_location_id=location)
        )
        record = create(
            owner,
            "/records",
            body=str(i),
            location_id=location,
            occurred_at=f"2024-01-01T0{i}:00:00Z",
            **share,
        )
        records.append(record["id"])
    day = friend.get(
        API + "/records/day", params={"date": "2024-01-01", "scope": "inbox", "author_id": author}
    ).json()
    assert [x["body"] for x in day["items"]] == ["0", "2", "3", "4"]
    assert day["segments"] == [[records[0], records[3]], [records[4]]]


def test_calendar_counts_unmapped_days_by_record_timezone_and_limits_photos_to_owner(client, make_user):
    author = make_user("journal_owner")
    other = make_user("journal_reader")
    connect(author, other)
    path = API + "/me/calendar?since=2024-02-29&until=2024-02-29"
    cover = photo(author)
    day = {"timezone": "Asia/Shanghai", "occurred_at": "2024-02-28T17:00:00Z"}
    moment = create(author, "/records", media_ids=[cover], **day)
    create(author, "/records", body="这天没有标地点", **day)
    create(author, "/records", body="前一天", timezone="UTC", occurred_at=day["occurred_at"])
    create(
        author, "/records", voice_pcm=b64encode(bytes(16000)).decode(),
        timezone="America/Los_Angeles", occurred_at="2024-03-01T03:11:00Z",
    )
    assert client.get(path).status_code == 401
    assert other.get(path).json() == []
    assert author.get(path).json() == [
        {"day": "2024-02-29", "count": 3, "cover_id": cover, "has_voice": True},
    ]
    assert len(author.get(API + "/records/day?date=2024-02-29").json()["items"]) == 3
    assert author.delete(API + "/records/" + moment["id"]).is_success
    assert author.get(path).json() == [
        {"day": "2024-02-29", "count": 2, "cover_id": None, "has_voice": True},
    ]
    assert author.get(API + "/me/calendar?since=2024-02-01&until=2024-01-01").status_code == 422
    assert author.get(API + "/me/calendar?since=2024-01-01&until=2024-03-01").status_code == 422


def test_my_routes_use_inclusive_local_dates_and_exact_owner_locations(client, make_user):
    owner, friend = make_user("walker"), make_user("reader")
    friend_id = connect(owner, friend)
    owner_id = owner.get(API + "/me").json()["id"]
    area = create(owner, "/places", name="街区", kind="area", point={"lat": 30, "lon": 110})
    cafe = create(
        owner, "/places", name="咖啡店", kind="place", parent_id=area["id"], point={"lat": 30, "lon": 110}
    )
    image = photo(owner)
    # Two visits to the same location in reverse insertion order. Both are on the first local day.
    second = create(
        owner,
        "/records",
        kind="review",
        location_id=cafe["id"],
        visibility="public",
        display_location_id=area["id"],
        occurred_at="2024-01-31T13:00:00Z",
        body="又喝了一杯",
    )
    first = create(
        owner,
        "/records",
        location_id=cafe["id"],
        visibility="selected",
        recipient_ids=[friend_id],
        display_location_id=area["id"],
        timezone="Pacific/Kiritimati",
        occurred_at="2024-01-30T10:00:00Z",
        body="早" * 130,
        media_ids=[image],
    )
    last = create(
        owner,
        "/records",
        location_id=cafe["id"],
        timezone="America/Los_Angeles",
        occurred_at="2024-02-02T07:59:59Z",
        body="晚安",
    )
    create(owner, "/records", location_id=area["id"], occurred_at="2024-01-31T08:00:00Z", body="只记下街区")
    create(owner, "/records", occurred_at="2024-02-01T10:00:00Z", body="没有地点")
    create(owner, "/records", occurred_at="2024-01-30T15:59:59Z", body="前一天")
    create(owner, "/records", occurred_at="2024-02-01T16:00:00Z", body="后一天")
    deleted = create(owner, "/records", occurred_at="2024-02-01T08:00:00Z", body="作废")
    assert owner.delete(API + "/records/" + deleted["id"]).is_success

    url = API + "/records/routes"
    span = {"since": "2024-01-31", "until": "2024-02-01"}
    result = owner.get(url, params=span).json()
    assert result["total"] == 5
    assert result["segments"] == [[first["id"], second["id"]], [last["id"]]]
    start, revisit, end = result["points"]
    assert start == {
        "id": first["id"],
        "place_id": cafe["id"],
        "name": "咖啡店",
        "lat": 30,
        "lon": 110,
        "occurred_at": "2024-01-31T00:00:00+14:00",
        "media_id": image,
        "body": "早" * 120,
    }
    assert revisit["id"] == second["id"] and revisit["place_id"] == cafe["id"]
    assert end["occurred_at"] == "2024-02-01T23:59:59-08:00" and end["media_id"] is None
    assert client.get(url, params=span).status_code == 401
    assert friend.get(url, params={**span, "author_id": owner_id, "scope": "inbox"}).json() == {
        "points": [],
        "segments": [],
        "total": 0,
    }
    for invalid in [{"since": "2024-02-02"}, {"until": "2024-02-30"}, {"since": "abc"}]:
        assert owner.get(url, params={**span, **invalid}).status_code == 422
    assert owner.get(url, params={"since": "2024-01-31"}).status_code == 422


def test_routes_connect_unparented_stops_without_bridging_cities(make_user):
    owner = make_user("local_walker")
    city = create(owner, "/places", name="甲城", kind="city")
    area = create(owner, "/places", name="旧城区", kind="area", parent_id=city["id"])
    other = create(owner, "/places", name="乙城", kind="city")
    stops = [
        ("图书馆", 30.01, "public", area["id"]),
        ("我的长椅", 30.02, "private", None),
        ("街角", 30.03, "public", None),
        ("球场", 30.04, "public", other["id"]),
        ("海边", 33.01, "public", None),
        ("民宿", 33.02, "private", None),
    ]
    ids = []
    for hour, (name, lat, scope, parent) in enumerate(stops):
        place = create(
            owner,
            "/places",
            name=name,
            scope=scope,
            kind="place",
            point={"lat": lat, "lon": 110},
            parent_id=parent,
        )
        entry = create(
            owner, "/records", body=name, location_id=place["id"], occurred_at=f"2024-01-03T0{hour}:00:00Z"
        )
        ids.append(entry["id"])
    day = "2024-01-03"
    result = owner.get(API + "/records/routes", params={"since": day, "until": day}).json()
    assert result["segments"] == [ids[:3], [ids[3]], ids[4:]]
    assert [p["id"] for p in result["points"]] == ids
    assert owner.get(API + "/records/day", params={"date": day}).json()["segments"] == result["segments"]


def test_friend_routes_only_include_current_shares_and_latest_mapped_local_day(client, make_user):
    owner, friend, other, stranger = [make_user(h) for h in ("walker", "viewer", "another", "newcomer")]
    author_id = owner.get(API + "/me").json()["id"]
    friend_id = connect(owner, friend)
    other_id = connect(owner, other)
    url = API + "/records/routes"
    span = {"author_id": author_id, "since": "2024-04-01", "until": "2024-04-30"}
    area = create(owner, "/places", name="城区", kind="area", lat=30, lon=110)
    park, shop = [
        create(owner, "/places", name=name, kind="place", parent_id=area["id"], lat=lat, lon=110)
        for name, lat in [("公园", 30.01), ("书店", 30.02)]
    ]

    def share(place, instant, **extra):
        payload = dict(
            body=place["name"],
            location_id=place["id"],
            display_location_id=place["id"],
            visibility="selected",
            recipient_ids=[friend_id],
            occurred_at=instant,
        )
        return create(owner, "/records", **(payload | extra))["id"]

    # Local calendar order can differ from UTC order. Later unplottable shares do not hide the last route.
    first = share(park, "2024-04-01T11:00:00Z", timezone="Pacific/Kiritimati")
    second = share(shop, "2024-04-01T12:00:00Z", timezone="Pacific/Kiritimati")
    earlier = share(shop, "2024-04-01T14:00:00Z", timezone="America/Los_Angeles")
    share(park, "2024-04-03T12:00:00Z", display_location_id=area["id"])
    share(shop, "2024-04-04T12:00:00Z", display_location_id=None)
    share(park, "2024-04-05T12:00:00Z", recipient_ids=[other_id])
    share(park, "2024-04-06T12:00:00Z", visibility="public", recipient_ids=[])
    share(shop, "2024-04-07T12:00:00Z", visibility="private", recipient_ids=[])
    removed = share(park, "2024-04-08T12:00:00Z")
    assert owner.delete(API + "/records/" + removed).is_success

    assert client.get(url, params=span).status_code == 401
    assert stranger.get(url, params=span).status_code == 404
    assert friend.get(url, params=span | {"author_id": "missing"}).status_code == 404
    assert owner.get(url, params=span).json()["total"] == 8
    visible = friend.get(url, params=span).json()
    assert visible["total"] == 3 and visible["segments"] == [[first, second], [earlier]]
    assert [p["place_id"] for p in visible["points"]] == [park["id"], shop["id"], shop["id"]]
    latest = friend.get(url, params=span | {"latest": True}).json()
    assert latest["total"] == 2 and latest["segments"] == [[first, second]]
    assert latest["points"][0]["occurred_at"] == "2024-04-02T01:00:00+14:00"
    april_one = friend.get(url, params=span | {"latest": True, "until": "2024-04-01"}).json()
    assert april_one["segments"] == [[earlier]]
    assert friend.get(url, params=span | {"since": "2024-04-03"}).json()["total"] == 0
    assert owner.put(API + f"/records/{second}/audience", json={"recipient_ids": [other_id]}).is_success
    assert friend.get(url, params=span | {"latest": True}).json()["segments"] == [[first]]
    assert friend.delete(API + "/friends/" + author_id).is_success
    assert friend.get(url, params=span).status_code == 404
    assert owner.put(API + "/blocks/" + other_id).is_success
    assert other.get(url, params=span).status_code == 404


def test_profile_stats_count_only_public_records_displayed_places_and_visible_likes(client, make_user):
    owner, friend, other = [make_user(h) for h in ("poster", "follower", "visitor")]
    url = API + "/users/" + owner.get(API + "/me").json()["id"]
    friend_id = connect(owner, friend)
    other_id = other.get(API + "/me").json()["id"]
    area = create(owner, "/places", name="城区", kind="area")
    park = create(owner, "/places", name="公园", kind="place", lat=30, lon=110)
    cafe = create(owner, "/places", name="咖啡店", kind="place", parent_id=area["id"], lat=30.1, lon=110)
    post = dict(body="逛逛", visibility="public", location_id=park["id"], display_location_id=park["id"])
    first = create(owner, "/records", **post)
    create(owner, "/records", **post)
    create(owner, "/records", **(post | {"location_id": cafe["id"], "display_location_id": area["id"]}))
    create(owner, "/records", body="私人", location_id=cafe["id"])
    shared = create(owner, "/records", **(post | {"visibility": "selected", "recipient_ids": [friend_id]}))
    deleted = create(owner, "/records", **post)
    for viewer, record in [(friend, first), (other, first), (friend, shared), (friend, deleted)]:
        assert viewer.put(API + "/records/" + record["id"] + "/like").is_success
    assert owner.delete(API + "/records/" + deleted["id"]).is_success
    expected = {"record_count": 3, "place_count": 1, "like_count": 2}
    assert client.get(url).json()["stats"] == owner.get(url).json()["stats"] == expected
    assert friend.put(API + "/blocks/" + other_id).is_success
    assert friend.get(url).json()["stats"] == expected | {"like_count": 1}
    assert client.get(url).json()["stats"] == expected


def test_profile_groups_belong_only_to_current_friend(client, make_user):
    author, viewer, other, stranger = [make_user(h) for h in ("member", "reader", "third", "guest")]
    author_id = connect(viewer, author)
    connect(other, author)
    url = API + "/users/" + author_id
    create(viewer, "/groups", name="恋人", member_ids=[author_id])
    create(viewer, "/groups", name="同学", member_ids=[author_id])
    create(viewer, "/groups", name="同事", member_ids=[])
    create(other, "/groups", name="朋友", member_ids=[author_id])
    assert set(viewer.get(url).json()["viewer_groups"]) == {"恋人", "同学"}
    assert other.get(url).json()["viewer_groups"] == ["朋友"]
    for visitor in (client, stranger, author):
        assert visitor.get(url).json()["viewer_groups"] == []
    assert viewer.delete(API + "/friends/" + author_id).is_success
    assert viewer.get(url).json()["viewer_groups"] == []


def test_confirmed_stops_and_stable_cursors(client, make_user):
    owner = make_user("passenger")
    payload = dict(
        name="我的停留地",
        lat=31,
        lon=111,
        arrived_at="2024-01-01T08:00:00Z",
        departed_at="2024-01-01T08:17:00Z",
        timezone="Asia/Shanghai",
    )
    bad = owner.post(API + "/records/stops", json={**payload, "timezone": "never/exists"})
    assert bad.status_code == 422 and bad.json()["request_id"] == bad.headers["X-Request-ID"]
    assert not owner.get(API + "/places?scope=private").json()["items"]
    headers = {"Idempotency-Key": "save-stop"}
    for _ in range(2):
        stop = owner.post(API + "/records/stops", headers=headers, json=payload).json()
        assert stop["visibility"] == "private" and stop["place"]["scope"] == "private"
        assert client.get(API + "/places/" + stop["place"]["id"]).status_code == 404
    assert len(owner.get(API + "/places?scope=private").json()["items"]) == 1
    for i in range(3):
        create(owner, "/records", body=f"足迹{i}", occurred_at=f"2024-05-01T0{i}:30:00Z")
    url = API + "/records?scope=mine&limit=2"
    cursor = owner.get(url).json()["next_cursor"]
    create(owner, "/records", body="刚刚创建")
    more = owner.get(url, params={"scope": "mine", "limit": 2, "cursor": cursor}).json()["items"]
    assert [i["body"] for i in more] == ["足迹0", stop["body"]]
    assert owner.get(url + "&q=刚刚&cursor=" + cursor).json()["items"][0]["body"] == "刚刚创建"
    assert (
        owner.post(
            API + "/records", headers={"Origin": "https://another.invalid"}, json={"body": "拒绝"}
        ).status_code
        == 403
    )


def test_record_engagement_retries_pagination_and_discovery(client, make_user):
    owner, reader, visitor = [make_user(h) for h in ("writer", "reader", "visitor")]
    place = create(owner, "/places", name="新城", kind="city")
    review = create(
        owner,
        "/records",
        kind="review",
        body="这个辣度刚刚好",
        visibility="public",
        location_id=place["id"],
        display_location_id=place["id"],
    )
    note = create(owner, "/records", body="今天没有下雨", visibility="public")
    url = API + "/records/" + review["id"]
    saved = API + "/favorites/record/" + review["id"]
    thread = url + "/comments"
    assert client.put(url + "/like").status_code == client.put(saved).status_code == 401
    assert client.post(thread, json={"body": "测试"}).status_code == 401
    assert reader.post(thread, json={"body": "   "}).status_code == 422
    message = {"body": "  可以点微辣吗？ "}
    headers = {"Idempotency-Key": "single-comment"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for path, flag, count in [
            (url + "/like", "liked", "like_count"),
            (saved, "favorited", "favorite_count"),
        ]:
            results = list(pool.map(reader.put, [path, path]))
            assert all(res.json()[flag] and res.json()[count] == 1 for res in results)
        calls = [pool.submit(reader.post, thread, json=message, headers=headers) for _ in range(2)]
        first, retry = [call.result().json() for call in calls]
    assert first == retry and first["body"] == "可以点微辣吗？" and first["can_delete"]
    assert reader.post(thread, json={"body": "改动评论"}, headers=headers).status_code == 409
    notices = owner.get(API + "/notifications").json()["items"]
    assert {n["kind"] for n in notices} == {"record_comment", "record_like"} and len(notices) == 2
    assert any(n["path"] == "/records/" + review["id"] + "#comments" for n in notices)
    assert all(n["subject"] == review["body"] for n in notices)
    read = owner.put(API + "/notifications/read", json={"ids": [notices[0]["id"]]})
    assert read.json()["unread_count"] == 1
    remaining = owner.get(API + "/notifications?only_unread=true").json()
    assert remaining["unread_count"] == 1 and remaining["items"] == notices[1:]
    assert len(owner.get(API + "/notifications").json()["items"]) == 2
    top = create(reader, "/discovery/feed", sort="hot")["items"][0]
    assert top["id"] == review["id"] and top["favorited"] and top["liked"]
    assert top["like_count"] == top["favorite_count"] == top["comment_count"] == 1
    assert not client.get(url).json()["liked"] and not visitor.get(url).json()["favorited"]
    second = owner.post(thread, json={"body": "当然可以"}).json()
    page = client.get(thread, params={"limit": 1}).json()
    assert page["total"] == 2 and page["items"][0]["id"] == second["id"]
    assert not page["items"][0]["can_delete"]
    more = client.get(thread, params={"limit": 1, "cursor": page["next_cursor"]}).json()
    assert more["items"][0]["id"] == first["id"] and more["next_cursor"] is None
    comment = thread + "/" + first["id"]
    assert visitor.delete(comment).status_code == 404
    assert owner.delete(f"{API}/records/{note['id']}/comments/{first['id']}").status_code == 404
    assert owner.delete(comment).status_code == 204
    assert reader.post(thread, json=message, headers=headers).status_code == 404
    assert owner.delete(thread + "/" + second["id"]).status_code == 204
    for _ in range(2):
        assert not reader.delete(url + "/like").json()["liked"]
        assert not reader.delete(saved).json()["favorited"]
    reset = owner.get(url).json()
    assert reset["like_count"] == reset["favorite_count"] == reset["comment_count"] == 0
    assert not owner.get(API + "/notifications").json()["items"]


def test_personal_engagement_and_audience_change(client, make_user):
    owner, reader, other = [make_user(h) for h in ("owner", "reader", "other")]
    one, two = connect(owner, reader), connect(owner, other)
    note = create(owner, "/records", visibility="selected", recipient_ids=[one, two], body="家里的小猫")
    url = API + "/records/" + note["id"]
    thread = url + "/comments"
    saved = API + "/favorites/record/" + note["id"]
    assert client.get(thread).status_code == 404
    assert reader.put(url + "/like").json()["liked"]
    assert reader.put(saved).json()["favorited"]
    comment = reader.post(thread, json={"body": "在家等你"}).json()
    assert owner.get(thread).json()["items"][0]["body"] == comment["body"]
    assert reader.get(API + "/records?scope=inbox").json()["items"][0]["comment_count"] == 1
    hidden = other.get(url).json()
    assert hidden["like_count"] == hidden["comment_count"] == hidden["favorite_count"] == 0
    assert other.get(thread).json()["items"] == []
    issue = {"kind": "record_comment", "target_id": comment["id"], "reason": "私密评论"}
    assert other.post(API + "/reports", json=issue).status_code == 404
    assert owner.put(url + "/audience", json={"recipient_ids": [two]}).is_success
    assert reader.get(thread).status_code == reader.put(saved).status_code == 404
    assert (
        reader.put(url + "/like").status_code == reader.post(thread, json={"body": "留言"}).status_code == 404
    )
    assert reader.get(API + "/favorites").json()["items"][0]["target"] is None
    assert reader.delete(saved).status_code == 204
    assert not owner.get(API + "/notifications?kind=record_comment").json()["items"]
    assert other.post(thread, json={"body": "只有我们知道"}).is_success
    assert owner.patch(url, json={"visibility": "private"}).is_success
    assert owner.post(thread, json={"body": "自己记一下"}).is_success
    assert owner.put(saved).json()["saved"]
    assert owner.get(thread).json()["total"] == 1
    assert other.get(thread).status_code == 404
    assert owner.patch(url, json={"visibility": "public"}).is_success
    assert client.get(thread).json()["total"] == client.get(url).json()["comment_count"] == 0
    assert client.get(url).json()["like_count"] == 0


def test_moderation_and_blocks_match_record_totals(client, make_user):
    owner, reader, mod = [make_user(h) for h in ("owner", "reader", "moderator")]
    admin_id = mod.get(API + "/me").json()["id"]
    with SessionLocal.begin() as db:
        db.get(User, admin_id).role = "admin"
    note = create(owner, "/records", body="随手拍", visibility="public")
    url = API + "/records/" + note["id"]
    thread = url + "/comments"
    comment = reader.post(thread, json={"body": "我也看到了"}).json()
    reader_id = comment["author"]["id"]
    assert reader.put(url + "/like").json()["liked"]
    assert reader.put(API + "/favorites/record/" + note["id"]).json()["saved"]
    issue = create(owner, "/reports", kind="record_comment", target_id=comment["id"], reason="检查")
    decision = "/admin/reports/" + issue["id"] + "/decisions"
    create(mod, decision, action="hide", reason="核实")
    assert client.get(thread).json()["total"] == client.get(url).json()["comment_count"] == 0
    assert not owner.get(API + "/notifications?kind=record_comment").json()["items"]
    create(mod, decision, action="restore", reason="误报")
    assert mod.put(API + "/blocks/" + reader_id).is_success
    assert mod.get(thread).json()["total"] == mod.get(url).json()["comment_count"] == 0
    assert client.get(thread).json()["total"] == 1
    assert owner.put(API + "/blocks/" + reader_id).is_success
    assert reader.get(thread).status_code == 404
    public = client.get(url).json()
    assert public["like_count"] == public["favorite_count"] == public["comment_count"] == 0
    assert not client.get(thread).json()["items"]
    assert owner.delete(API + "/blocks/" + reader_id).is_success
    assert reader.delete(thread + "/" + comment["id"]).status_code == 204
    assert client.get(thread).json()["total"] == 0


def test_favorites_recheck_visibility_and_both_photo_variants(make_user):
    owner, reader = make_user("mountain"), make_user("coast")
    friend = connect(owner, reader)
    image = photo(owner)
    story = create(owner, "/records", body="小猫午睡", visibility="public", media_ids=[image])
    url = API + "/records/" + story["id"]
    saved = API + "/favorites/record/" + story["id"]
    assert reader.put(saved).json()["saved"]
    assert reader.post(url + "/comments", json={"body": "今天见过它"}).is_success

    def check_access(visible):
        row = reader.get(API + "/favorites?kind=record").json()["items"][0]
        if visible:
            assert row["target"]["favorited"] and row["target"]["media_ids"] == [image]
        else:
            assert row["target"] is None and image not in str(row)
            assert reader.put(saved).status_code == 404
        for path in (
            url,
            url + "/comments",
            API + "/media/" + image,
            API + "/media/" + image + "?variant=thumb",
        ):
            assert reader.get(path).status_code == (200 if visible else 404)

    check_access(True)
    assert owner.patch(url, json={"visibility": "private"}).is_success
    check_access(False)
    assert owner.patch(url, json={"visibility": "selected", "recipient_ids": [friend]}).is_success
    check_access(True)
    assert not reader.get(url + "/comments").json()["items"]
    assert owner.patch(url, json={"visibility": "public"}).is_success
    assert owner.put(API + "/blocks/" + friend).is_success
    check_access(False)
    assert owner.delete(API + "/blocks/" + friend).is_success
    check_access(True)
    assert owner.delete(url).is_success
    check_access(False)
    assert reader.delete(saved).status_code == 204
    assert not reader.get(API + "/favorites").json()["items"]


def test_timed_record_disappears_from_public_surfaces_but_author_can_keep_editing(client, make_user):
    author, reader = make_user("writer"), make_user("walker")
    place_id = create(author, "/places", name="公园", kind="place", lat=30, lon=110)["id"]
    media_id = photo(author)
    published = create(
        author, "/records", visibility="public", share_duration="30m", body="草地音乐会",
        media_ids=[media_id], location_id=place_id, display_location_id=place_id,
        occurred_at="2024-03-12T07:00:00Z",
    )
    record_id = published["id"]
    detail = API + "/records/" + record_id
    media = API + "/media/" + media_id
    saved = API + "/favorites/record/" + record_id
    profile = API + "/users/" + published["author"]["id"]
    recent = API + "/records?recent=true&node_id=" + place_id
    assert timedelta(minutes=29) < datetime.fromisoformat(published["expires_at"]) - now() <= timedelta(minutes=30)
    edited = author.patch(detail, json={"body": "音乐会开始了"}).json()
    assert edited["expires_at"] == published["expires_at"]
    public = client.get(recent).json()["items"][0]
    assert public["occurred_at"] == "2024-03-12"
    assert datetime.fromisoformat(public["published_at"]).minute % 10 == 0
    assert reader.put(saved).is_success and reader.put(detail + "/like").is_success
    assert reader.get(profile).json()["stats"]["like_count"] == 1
    assert client.get(media).is_success
    with SessionLocal.begin() as db:
        db.get(Record, record_id).expires_at = now() - timedelta(seconds=1)
    for path in (detail, media, detail + "/comments"):
        assert reader.get(path).status_code == 404
    assert reader.put(saved).status_code == reader.put(detail + "/like").status_code == 404
    assert reader.get(API + "/favorites").json()["items"][0]["target"] is None
    assert not any(client.get(profile).json()["stats"].values())
    assert not client.get(recent).json()["items"]
    assert not client.get(API + "/search?scope=records&q=音乐会").json()["items"]
    assert not create(author, "/discovery/feed", sort="hot")["items"]
    private = author.get(API + "/records?scope=mine&visibility=private").json()["items"][0]
    assert private["expired"] and private["display_location_id"] is None
    assert private["place"]["id"] == place_id and author.get(media).is_success
    stale = author.patch(detail, json={"visibility": "public"}, headers={"If-Match": str(edited["version"])})
    assert stale.status_code == 412
    kept = author.patch(detail, json={"body": "昨天的回忆"}, headers={"If-Match": str(private["version"])})
    assert kept.json()["visibility"] == "private" and reader.get(detail).status_code == 404


def test_timed_friend_routes_and_photos_obey_individual_recipients(make_user):
    author, friend, other = [make_user(handle) for handle in ("singer", "listener", "pianist")]
    recipients = [connect(author, friend), connect(author, other)]
    place_id = create(author, "/places", name="草坪", kind="place", lat=30, lon=110)["id"]
    item = create(
        author, "/records", visibility="selected", recipient_ids=recipients, share_duration="2h",
        location_id=place_id, display_location_id=place_id, occurred_at="2024-01-10T08:00:00Z",
    )
    detail = API + "/records/" + item["id"]
    thread = detail + "/comments"
    image = photo(friend)
    url = API + "/media/" + image
    reply = friend.post(thread, json={"media_ids": [image]}).json()
    assert reply["media_ids"] == [image]
    assert author.get(thread).json()["items"][0]["media_ids"] == [image]
    assert author.get(url).is_success and other.get(url).status_code == 404
    assert not other.get(thread).json()["items"]
    assert friend.put(detail + "/reaction", json={"kind": "sticker"}).is_success
    assert other.put(detail + "/reaction", json={"kind": "together"}).is_success
    path = API + "/records/routes?since=2024-01-10&until=2024-01-10&author_id=" + item["author"]["id"]
    assert set(author.get(path).json()["points"][0]["reactions"]) == {"sticker", "together"}
    shared = friend.get(path).json()["points"][0]
    assert shared["reactions"] == ["sticker"]
    assert datetime.fromisoformat(shared["expires_at"]) == datetime.fromisoformat(item["expires_at"])
    with SessionLocal.begin() as db:
        db.get(Record, item["id"]).expires_at = now() - timedelta(seconds=1)
    assert not friend.get(path).json()["points"]
    assert not friend.get(API + "/records?scope=inbox").json()["items"]
    assert friend.put(detail + "/reaction", json={"kind": "pat"}).status_code == 404
    assert author.get(url).status_code == 404
    assert "reactions" not in author.get(path).json()["points"][0]
    assert not author.get(detail).json()["recipient_ids"]


def test_private_photo_stops_and_local_midnight_sharing(make_user, client):
    owner = make_user("visitor")
    photo_id = photo(owner)
    payload = dict(
        name="小径", lat=31, lon=111, arrived_at="2024-01-01T08:00:00Z", departed_at="2024-01-01T08:17:00Z",
        timezone="Asia/Shanghai", media_ids=[photo_id],
    )
    assert owner.post(API + "/records/stops", json={**payload, "duration_minutes": 18}).status_code == 422
    stop = create(owner, "/records/stops", **payload, duration_minutes=10)
    assert stop["media_ids"] == [photo_id] and stop["duration_minutes"] == 10
    assert client.get(API + "/media/" + photo_id).status_code == 404
    point = stop["location_id"]
    assert owner.get(API + "/records?scope=mine&node_id=" + point).json()["items"][0]["id"] == stop["id"]
    zone = ZoneInfo("Asia/Shanghai")
    item = create(owner, "/records", visibility="public", body="晚霞", share_duration="tonight")
    midnight = datetime.fromisoformat(item["expires_at"]).astimezone(zone)
    assert midnight.hour == midnight.minute == midnight.second == 0
    assert midnight.date() == datetime.fromisoformat(item["created_at"]).astimezone(zone).date() + timedelta(days=1)
    detail = API + "/records/" + item["id"]
    withdrawn = owner.put(detail + "/audience", json={"visibility": "private"}).json()
    assert withdrawn["expires_at"] is None and client.get(detail).status_code == 404


def relay_scene(host):
    city = create(host, "/places", kind="city", name="武汉")
    spot = create(host, "/places", kind="place", parent_id=city["id"], name="东湖边", point={"lat": 30, "lon": 110})
    data = dict(
        body="湖边的晚霞", visibility="public", location_id=spot["id"], display_location_id=spot["id"],
        media_ids=[photo(host)], occurred_at="2020-01-01T11:33:18Z",
    )
    record = create(host, "/records", **data)
    return city["id"], spot["id"], record


def test_photo_relay_keeps_public_notes_independent_and_groups_map_results(client, make_user):
    host, guest, other = [make_user(h) for h in ("starter", "camera", "bystander")]
    city, spot, source = relay_scene(host)
    post = API + "/records/" + source["id"]
    prompt = {"prompt": "一人一张湖边的天空", "version": source["version"]}
    assert other.post(post + "/relay", json=prompt).status_code == 404
    assert host.post(post + "/relay", json={**prompt, "version": 0}).status_code == 412
    key = {"Idempotency-Key": "start"}
    root = host.post(post + "/relay", json=prompt, headers=key).json()
    assert host.post(post + "/relay", json=prompt, headers=key).json() == root
    assert host.post(post + "/relay", json=prompt).status_code == 409
    album = API + "/relays/" + root["id"]
    shots = album + "/frames"
    assert client.get(post).json()["relay"]["id"] == root["id"]
    shot = {"place_id": spot, "image_id": photo(guest), "body": "跑完步刚好遇见日落"}
    assert guest.post(shots, json={**shot, "place_id": city}).status_code == 409
    assert guest.post(shots, json={**shot, "image_id": source["media_ids"][0]}).status_code == 422
    assert not guest.get(API + "/records?scope=mine").json()["items"]
    retry = {"Idempotency-Key": "relay-photo"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: guest.post(shots, json=shot, headers=retry), range(2)))
    assert all(result.status_code == 201 for result in replies)
    assert replies[0].json() == replies[1].json()
    child = replies[0].json()["record_id"]
    assert guest.post(shots, json={**shot, "body": "又来"}, headers=retry).status_code == 409
    card = client.get(API + "/records/" + child).json()
    assert card["visibility"] == "public" and card["place"]["id"] == spot
    assert card["relay"]["photos"] == card["relay"]["contributors"] == 2
    pages = client.get(album, params={"limit": 1}).json()
    assert pages["items"][0]["id"] == source["id"] and pages["next_cursor"]
    assert "occurred_at" not in pages["items"][0] and "2020-01-01" not in str(pages)
    second = client.get(album, params={"cursor": pages["next_cursor"]}).json()
    assert second["items"][0]["id"] == child
    assert second["items"][0]["image_id"] == shot["image_id"]
    assert second["items"][0]["published_at"][15] == "0"
    nearby = dict(sort="nearby", center={"lat": 30, "lon": 110}, radius_m=500)
    items = create(client, "/discovery/feed", **nearby)["items"]
    assert [item["id"] for item in items] == [source["id"]]
    assert create(client, "/discovery/feed", **nearby, q="跑完")["items"][0]["id"] == child
    assert len(create(client, "/discovery/feed", sort="latest", q="一人一张")["items"]) == 2
    notices = API + "/notifications?kind=relay"
    assert host.get(notices).json()["items"][0]["path"] == f"/relays/{root['id']}?photo={child}"
    assert other.delete(shots + "/" + child).status_code == 403
    assert host.delete(shots + "/" + child).status_code == 204
    assert not host.get(notices).json()["items"]
    assert client.get(album).json()["photos"] == 1
    assert "relay" not in client.get(API + "/records/" + child).json()
    assert client.get(API + "/media/" + shot["image_id"]).is_success
    assert host.delete(shots + "/" + source["id"]).status_code == 204
    assert client.get(album).status_code == 404 and client.get(post).is_success
    assert guest.post(shots, json=shot).status_code == 404


def test_relay_rejects_hidden_location_and_drops_revoked_frames(client, make_user):
    host, guest = make_user("relayhost"), make_user("relayguest")
    city, spot, source = relay_scene(host)
    path = API + "/records/" + source["id"]
    for display in (None, city):
        row = host.patch(path, json={"display_location_id": display}).json()
        assert host.post(path + "/relay", json={"prompt": "看看落日", "version": row["version"]}).status_code == 422
    row = host.patch(path, json={"display_location_id": spot}).json()
    relay = create(host, "/records/" + row["id"] + "/relay", prompt="看看落日", version=row["version"])
    url = "/relays/" + relay["id"]
    shot = create(guest, url + "/frames", place_id=spot, image_id=photo(guest))
    own = API + "/records/" + shot["record_id"]
    assert guest.patch(own, json={"visibility": "private"}).is_success
    assert client.get(API + url).json()["photos"] == 1
    assert guest.patch(own, json={"visibility": "public", "display_location_id": spot}).is_success
    assert "relay" not in client.get(own).json()
    assert not host.get(API + "/notifications?kind=relay").json()["items"]
    latest = create(guest, url + "/frames", place_id=spot, image_id=photo(guest, "next"))
    assert host.patch(path, json={"display_location_id": city}).is_success
    assert client.get(API + url).status_code == 404
    assert "relay" not in client.get(API + "/records/" + latest["record_id"]).json()
    assert host.patch(path, json={"display_location_id": spot}).is_success
    assert "relay" not in client.get(path).json()


def test_relay_expiry_and_blocks_filter_counts_notifications_and_photos(client, make_user, monkeypatch):
    host, guest, visitor = [make_user(h) for h in ("hostshot", "guestshot", "othershot")]
    _, spot, source = relay_scene(host)
    relay = create(host, "/records/" + source["id"] + "/relay", prompt="看看这条街", version=source["version"])
    path = "/relays/" + relay["id"]
    shot = create(guest, path + "/frames", place_id=spot, image_id=photo(guest), share_duration="30m")
    assert client.get(API + path).json()["photos"] == 2
    uid = guest.get(API + "/me").json()["id"]
    assert visitor.put(API + "/blocks/" + uid).is_success
    assert visitor.get(API + path).json()["contributors"] == 1
    assert visitor.get(API + "/records/" + source["id"]).json()["relay"]["photos"] == 1
    assert visitor.get(API + "/records/" + shot["record_id"]).status_code == 404
    with monkeypatch.context() as later:
        future = now() + timedelta(hours=1)
        later.setattr("app.core.now", lambda: future)
        assert client.get(API + path).json()["photos"] == 1
        assert not host.get(API + "/notifications?kind=relay").json()["items"]
    assert host.put(API + "/blocks/" + uid).is_success
    assert guest.get(API + path).status_code == 404
    assert client.get(API + path).json()["photos"] == 1
    assert "relay" not in client.get(API + "/records/" + shot["record_id"]).json()
    assert host.delete(API + "/records/" + source["id"]).is_success
    assert client.get(API + path).status_code == 404
