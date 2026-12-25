from io import BytesIO

from PIL import Image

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
