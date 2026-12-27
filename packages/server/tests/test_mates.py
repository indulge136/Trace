from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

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


def test_meal_board_filters_and_separate_created_and_replied_history(make_user):
    host, guest = make_user("meal_host"), make_user("meal_guest")
    legacy = create(host, body="晚餐后打游戏", mode="online", topics=[{"name": "游戏"}])
    walk = create(host, body="午餐后散步", mode="offline")
    lunch = create(
        host, body="楼下吃一顿", meal_type="午餐", topics=[{"name": "江西菜"}],
        preferences=[{"name": "随和不强求聊天"}, {"name": "各付各的"}],
    )
    dinner = create(host, body="尝尝新口味", meal_type="晚餐", topics=[{"name": "江西菜"}])
    flexible = create(host, body="食堂碰头", meal_type="不限餐次", preferences=[{"name": "各付各的"}])
    assert lunch["mode"] == "offline" and legacy["meal_type"] is None
    meals = {lunch["id"], dinner["id"], flexible["id"]}
    history = {legacy["id"], walk["id"]}
    assert {p["id"] for p in search(guest)} == meals | history
    assert {p["id"] for p in search(guest, meals_only=True)} == meals
    assert not search(guest, meals_only=True, mode="online")
    assert [p["id"] for p in search(guest, meal_type="午餐")] == [lunch["id"]]
    assert [p["id"] for p in search(guest, meals_only=True, q="晚餐")] == [dinner["id"]]
    assert [p["id"] for p in search(guest, meal_type="不限餐次")] == [flexible["id"]]
    filters = dict(meals_only=True, topic_names=["江西菜"], required_preference_names=["各付各的"])
    results = search(guest, **filters)
    assert [p["id"] for p in results] == [lunch["id"]]
    assert {"江西菜", "各付各的"}.issubset(results[0]["match_reasons"])
    assert not search(guest, meal_type="晚餐", **filters)

    def mine(account, **query):
        result = account.get(API + "/me/mates", params=query)
        assert result.is_success
        return {post["id"] for post in result.json()["items"]}

    assert mine(host) == meals | history
    assert mine(host, collection="meals") == meals
    assert mine(host, collection="legacy") == history
    for post in (legacy, dinner):
        create(guest, MATES + "/" + post["id"] + "/replies", body="我也来")
    assert mine(guest, scope="replied", collection="legacy") == {legacy["id"]}
    assert mine(guest, scope="replied", collection="meals") == {dinner["id"]}
    assert mine(guest, scope="replied") == {dinner["id"], legacy["id"]}


def test_meal_week_matches_search_across_midnight_and_overlapping_slots(make_user):
    host, viewer = make_user("week_host"), make_user("week_guest")
    zone = "Asia/Shanghai"
    tomorrow = core.now().astimezone(ZoneInfo(zone)) + timedelta(days=1)
    start = tomorrow.replace(hour=23, minute=30, second=0, microsecond=0)
    slots = [
        dict(kind="once", timezone=zone, start_at=start.isoformat(),
             end_at=(start + timedelta(hours=2)).isoformat()),
        dict(kind="weekly", timezone=zone, iso_weekday=start.isoweekday(), start_minute=1410, duration_min=60),
    ]
    meal = create(host, body="一份热汤", meal_type="夜宵", windows=slots)
    create(host, body="热汤再加一份", meal_type="夜宵", windows=slots,
           expires_at=(start + timedelta(minutes=30)).isoformat())
    create(host, body="热汤，时间商量", meal_type="晚餐")
    create(host, body="吃凉面", meal_type="午餐", windows=slots)
    create(host, body="热汤群", mode="offline", windows=slots)
    create(viewer, body="自己煮热汤", meal_type="晚餐", windows=slots)
    criteria = {"q": "热汤", "limit": 1}
    week = create(viewer, MATES + "/week", timezone=zone, filters=criteria)
    assert week["flexible_count"] == 1
    assert len(week["days"]) == 7
    for day in week["days"]:
        window = {key: day[key] for key in ("start_at", "end_at")}
        matches = search(viewer, q="热汤", meals_only=True, meal_type="夜宵", time_ranges=[window])
        assert day["counts"].get("夜宵", 0) == len(matches)
    assert week["days"][1]["counts"] == {"夜宵": 2}
    assert week["days"][2]["counts"] == {"夜宵": 1}
    assert viewer.put(API + "/blocks/" + meal["author"]["id"]).is_success
    hidden = create(viewer, MATES + "/week", timezone=zone)
    assert hidden["flexible_count"] == 0 and not any(day["counts"] for day in hidden["days"])
    assert viewer.post(MATES + "/week", json={"timezone": "bad/tz"}).status_code == 422


def test_meal_type_edits_are_versioned_and_online_invitations_are_rejected(make_user):
    host, guest = make_user("diner"), make_user("guest")
    for mode in ("online", "either"):
        invalid = {"body": "不见面", "meal_type": "晚餐", "mode": mode}
        assert host.post(MATES, json=invalid).status_code == 422
    assert not search(guest)
    post = create(host, body="早起去过早", meal_type="早餐", mode="offline")
    path = MATES + "/" + post["id"]
    match = {"If-Match": str(post["version"])}
    invalid = {"mode": "online", "meal_type": "夜宵", "body": "改成晚上"}
    assert host.patch(path, json=invalid, headers=match).status_code == 422
    assert guest.get(path).json()["meal_type"] == "早餐"
    changes = {"body": "晚上吃烧烤", "meal_type": "夜宵", "topics": [{"name": "烧烤"}]}
    updated = host.patch(path, json=changes, headers=match).json()
    assert updated["meal_type"] == "夜宵" and updated["mode"] == "offline"
    assert host.patch(path, json={"meal_type": "午餐"}, headers=match).status_code == 412
    assert host.patch(path, json={"body": "校门口吃烧烤"}).json()["meal_type"] == "夜宵"
    assert not search(guest, meal_type="早餐")
    assert search(guest, meal_type="夜宵", topic_names=["烧烤"])[0]["id"] == post["id"]


def test_dining_intent_keeps_quiet_preferences_times_and_places_without_hobby_tags(make_user):
    viewer = make_user("meal_parser")
    city = create(viewer, API + "/places", name="清水县", kind="city")
    area = create(viewer, API + "/places", name="河湾街", kind="area", parent_id=city["id"])
    original = create(viewer, body="旧帖", topics=[{"name": n} for n in ("江西菜", "游戏", "桌游", "慢热", "火锅")])

    def parse(text):
        return create(viewer, MATES + "/interpret", text=text, dining=True)

    result = parse(
        "刚搬来清水县，工作日中午十一点半到一点在河湾街吃江西菜不想聊天，"
        "我是慢热的i人，想找长期饭搭子，饭钱AA吧，偶尔玩游戏和桌游。"
    )
    assert result["mode"] == "offline" and result["node"]["id"] == area["id"]
    assert result["meal_type"] == "午餐" and result["topics"] == [original["topics"][0]]
    assert {p["name"] for p in result["preferences"]} == {
        "随和不强求聊天", "各付各的", "刚来到这座城市", "长期饭搭子", "慢热",
    }
    assert not result["notices"]
    assert [w["iso_weekday"] for w in result["windows"]] == [1, 2, 3, 4, 5]
    assert all(w["start_minute"] == 690 and w["duration_min"] == 90 for w in result["windows"])

    proposal = parse("周五下班去清水县不想吃火锅还是想吃赣菜，只约这一顿，我来带路，想认识新朋友")
    assert proposal["meal_type"] == "晚餐" and proposal["node"]["id"] == city["id"]
    assert proposal["topics"] == [{"name": "江西菜"}] and proposal["notices"]
    assert {p["name"] for p in proposal["preferences"]} == {"只约这一顿", "我来带路", "想认识新朋友"}
    assert proposal["windows"][0]["start_minute"] == 1080
    morning = parse("不想一个人吃早饭，周日早晨七点五十到八点半一起吃汤包，不用尬聊")
    assert morning["meal_type"] == "早餐" and morning["topics"] == [{"name": "汤包"}]
    assert morning["windows"][0]["start_minute"] == 470 and morning["windows"][0]["duration_min"] == 40
    assert morning["preferences"] == [{"name": "随和不强求聊天"}]
    assert not viewer.get(API + "/topics", params={"q": "汤包"}).json()["items"]
    assert parse("玩桌游或游戏，顺便一起吃顿饭，不吃火锅")["topics"] == []
    assert parse("周末下午茶想喝拿铁")["topics"] == [{"name": "咖啡"}]
    assert parse("周五晚上吃宵夜")["meal_type"] == "夜宵"
    dinner = parse("周一到周五晚上七点一起吃饭，不要求聊天")
    assert len(dinner["windows"]) == 5 and dinner["windows"][0]["start_minute"] == 19 * 60
    assert dinner["preferences"] == [{"name": "随和不强求聊天"}]
    assert parse("线上约饭")["notices"]
    legacy = create(viewer, MATES + "/interpret", text="线上一起玩游戏")
    assert "meal_type" not in legacy and legacy["mode"] == "online"
    assert legacy["topics"] == [original["topics"][1]]
