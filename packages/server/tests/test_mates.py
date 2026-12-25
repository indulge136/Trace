from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import core
from app.modules.mates.schedule import (
    OnceWindow,
    TimeRange,
    WeeklyWindow,
    is_expired,
    next_overlap,
)

API = "/api/v1"
MATES = API + "/mates"


def create(client, url=MATES, **values):
    result = client.post(url, json=values)
    assert result.is_success, result.text
    return result.json()


def search(client, **conditions):
    return create(client, MATES + "/search", **conditions)["items"]


def test_cross_midnight_weekdays_and_minimum_overlap():
    now = datetime.fromisoformat("2030-01-07T18:00:00+08:00").astimezone(UTC)
    zone = "Asia/Shanghai"
    windows = [
        WeeklyWindow(kind="weekly", iso_weekday=2, start_minute=720, duration_min=60, timezone=zone),
        WeeklyWindow(kind="weekly", iso_weekday=4, start_minute=1140, duration_min=120, timezone=zone),
        OnceWindow(
            kind="once",
            start_at="2030-01-11T23:00:00+08:00",
            end_at="2030-01-12T01:00:00+08:00",
            timezone=zone,
        ),
    ]
    for day, start, end, minutes, expected in [
        (8, "12:30", "14:00", 30, True),
        (8, "19:00", "20:00", 15, False),
        (10, "12:00", "13:00", 15, False),
        (10, "20:30", "21:30", 31, False),
        (10, "20:30", "21:30", 30, True),
        (12, "00:30", "01:30", 30, True),
        (12, "01:00", "02:00", 1, False),
    ]:
        query = TimeRange(
            start_at=f"2030-01-{day:02}T{start}:00+08:00", end_at=f"2030-01-{day:02}T{end}:00+08:00"
        )
        assert bool(next_overlap(windows, [query], now, None, minutes)) == expected
    overnight = WeeklyWindow(
        kind="weekly",
        iso_weekday=5,
        start_minute=1380,
        duration_min=120,
        timezone=zone,
        valid_until="2030-01-11",
    )
    evening = TimeRange(start_at="2030-01-11T16:30:00Z", end_at="2030-01-11T17:30:00Z")
    assert next_overlap([overnight], [evening], now, None, 30)
    assert is_expired([overnight], evening.end_at, None)
    assert not next_overlap([overnight], [evening], now, evening.start_at, 0)


def test_discovery_topics_area_and_distance(make_user):
    owner, reader = make_user("author"), make_user("viewer")
    city = create(owner, API + "/places", name="新城市", kind="city")
    area = create(owner, API + "/places", name="新区域", kind="area", parent_id=city["id"])
    point = create(
        owner,
        API + "/places",
        name="林间",
        kind="place",
        parent_id=area["id"],
        point={"lat": 30.6, "lon": 114.2},
    )
    post = create(
        owner,
        body="寻找自然观察爱好者",
        node_id=area["id"],
        mode="either",
        topics=[{"name": "城市采声"}, {"name": "自然观察"}],
        preferences=[{"name": "慢慢走"}],
    )
    first = post["topics"][0]["id"]
    args = dict(topic_ids=[first], required_preference_ids=[post["preferences"][0]["id"]])
    assert search(reader, mode="online", **args)[0]["id"] == post["id"]
    assert not search(reader, mode="offline", node_id=point["id"], **args)
    found = search(reader, mode="offline", node_id=point["id"], include_ancestor_posts=True, **args)
    assert "区域覆盖" in found[0]["match_reasons"]
    assert not search(reader, topic_match="all", topic_ids=[first, "absent"])
    assert not search(reader, required_preference_ids=[first])
    create(owner, body="路过时一起捡树叶", mode="offline", node_id=point["id"])
    nearby = search(reader, mode="offline", center={"lat": 30.6, "lon": 114.2}, radius_m=100, sort="distance")
    assert len(nearby) == 1 and nearby[0]["distance_m"] == 0
    assert len(search(reader, mode="offline", node_id=city["id"])) == 2
    assert not search(owner)


def test_free_topic_admin_alias_and_merge(make_user):
    owner, admin = make_user("creator"), make_user("manager")
    with core.SessionLocal() as db:
        db.scalar(select(core.User).filter_by(handle="manager")).role = "admin"
        db.commit()
    post = create(
        owner, body="来做翻译练习", topics=[{"name": "  Ｃ＋＋  "}, {"name": "c++"}, {"name": "cpp"}]
    )
    assert len(post["topics"]) == 2
    old, target = [item["id"] for item in post["topics"]]
    aliases = f"{API}/admin/topics/{old}/aliases"
    assert owner.put(aliases, json={"aliases": ["C 加加"]}).status_code == 403
    assert admin.put(aliases, json={"aliases": ["C 加加"]}).is_success
    assert admin.put(aliases, json={"aliases": ["cpp"]}).status_code == 409
    assert search(admin, q="C 加加")[0]["id"] == post["id"]
    create(admin, API + "/admin/topics/merge", source_id=old, target_id=target)
    assert search(admin, topic_ids=[old])[0]["topics"] == [{"id": target, "name": "cpp"}]
    assert search(admin, topic_names=["C 加加"])[0]["matched_topic_ids"] == [target]


def test_flexible_search_and_deadlines(make_user):
    owner, guest = make_user("poster"), make_user("visitor")
    post = create(owner, body="有空一起散步")
    start = core.now() + timedelta(hours=3)
    ranges = [{"start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()}]
    assert not search(guest, time_ranges=ranges)
    match = search(guest, time_ranges=ranges, include_flexible=True)[0]
    assert match["next_overlap"] is None and match["id"] == post["id"]
    path = MATES + "/" + post["id"]
    response = owner.patch(path, json={"windows": [{"kind": "once", "timezone": "UTC", **ranges[0]}]})
    assert response.is_success, response.text
    assert search(guest, time_ranges=ranges, min_overlap_min=60)[0]["next_overlap"]
    assert not search(guest, time_ranges=ranges, min_overlap_min=61)
    assert owner.patch(path, json={"body": "昨日版本"}, headers={"If-Match": "1"}).status_code == 412


def test_concurrent_responses_authorization_and_lifecycle(make_user):
    owner, guest, other = make_user("host"), make_user("guest"), make_user("other")
    headers = {"Idempotency-Key": "new-post"}
    data = {"body": "一起逛社区旧书市集"}
    created = owner.post(MATES, json=data, headers=headers).json()
    assert owner.post(MATES, json=data, headers=headers).json()["id"] == created["id"]
    assert owner.post(MATES, json={"body": "新内容"}, headers=headers).status_code == 409
    path = MATES + "/" + created["id"]
    replies = path + "/replies"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(person.post, replies, json={"body": "可以参加"}) for person in (guest, other)]
        first, second = [future.result() for future in futures]
    assert first.is_success and second.is_success
    root_id = first.json()["id"]
    assert guest.post(replies, json={"body": "另开一条"}).status_code == 409
    assert other.post(replies, json={"body": "插话", "root_id": root_id}).status_code == 403
    assert guest.put(path + "/status", json={"status": "closed"}).status_code == 403
    assert owner.put(path + "/status", json={"status": "paused"}).is_success
    create(owner, replies, root_id=root_id, body="周三见")
    assert not search(other)
    assert owner.get(path).json()["responder_count"] == 2
    assert owner.put(path + "/status", json={"status": "closed"}).is_success
    assert guest.post(replies, json={"root_id": root_id, "body": "继续"}).status_code == 409
    assert guest.delete(API + "/mate-replies/" + root_id).status_code == 204
    assert len(owner.get(replies).json()["items"]) == 1
    assert owner.put(path + "/status", json={"status": "open"}).is_success
    assert owner.delete(path).status_code == 204
    assert guest.get(replies).status_code == 404


def test_local_suggestions_are_editable_filters_not_auto_published(make_user):
    viewer = make_user("curious")
    place = create(viewer, API + "/places", name="清水县", kind="city")
    topic = create(viewer, body="找人一起录音", topics=[{"name": "自然录音"}])["topics"][0]
    parsed = create(viewer, MATES + "/interpret", text="在清水县线下自然录音，周二午休、周四晚上")
    assert parsed["mode"] == "offline"
    assert parsed["node"]["id"] == place["id"] and parsed["topics"] == [topic]
    assert [(item["iso_weekday"], item["start_minute"]) for item in parsed["windows"]] == [
        (2, 720),
        (4, 1140),
    ]
    proposal = create(viewer, MATES + "/interpret", text="工作日线上一起赏石，每周五下午不方便")
    assert proposal["mode"] == "online" and proposal["node"] is None
    assert proposal["notices"] and proposal["topics"] == [{"name": "赏石"}]
    assert not viewer.get(API + "/topics", params={"q": "赏石"}).json()["items"]
    specific = create(viewer, MATES + "/interpret", text="工作日晚上八点到十点")
    assert len(specific["windows"]) == 5
    assert all(w["duration_min"] == 120 and w["start_minute"] == 1200 for w in specific["windows"])
    assert len(viewer.get(API + "/me/mates").json()["items"]) == 1


def test_reference_permissions_and_own_favorites(make_user):
    author, writer, reader = make_user("traveler"), make_user("writer"), make_user("follower")
    place = create(author, API + "/places", name="星河市", kind="city")
    record = create(
        author,
        API + "/records",
        body="街上有新的展览",
        kind="review",
        visibility="public",
        location_id=place["id"],
        display_location_id=place["id"],
    )
    result = create(writer, body="有人想去看展吗", node_id=place["id"], source_record_id=record["id"])
    assert result["source_record"]["body"] == record["body"]
    path = MATES + "/" + result["id"]
    assert reader.put(API + "/favorites/mate/" + result["id"]).is_success
    assert author.put(
        API + "/records/" + record["id"] + "/audience", json={"visibility": "private"}
    ).is_success
    assert reader.get(path).json()["source_record_id"] is None
    assert reader.get(API + "/favorites").json()["items"][0]["target"]["source_record"] is None
    changed = writer.patch(path, json={"mode": "online"}).json()
    assert changed["node_id"] is None and changed["source_record_id"] is None
    assert reader.put(API + "/blocks/" + result["author"]["id"]).is_success
    assert reader.get(path).status_code == 404
    assert not search(reader)
    assert reader.get(API + "/favorites").json()["items"][0]["target"] is None
