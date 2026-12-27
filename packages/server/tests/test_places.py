from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app import core

API = "/api/v1"


def create(client, path, **data):
    response = client.post(API + path, json=data)
    assert response.is_success, response.text
    return response.json()


def make_directory(client):
    city = create(client, "/places", kind="city", name="海湾城")
    region = create(client, "/places", kind="area", parent_id=city["id"], name="岛南", aliases=["南岛"])
    area = create(client, "/places", kind="area", parent_id=region["id"], name="海岸线")
    point = create(
        client,
        "/places",
        kind="place",
        parent_id=area["id"],
        name="读书亭",
        point={"lat": 30.9, "lon": 120.6},
        aliases=["The Nook", "the Nook", "读书亭"],
    )
    return city["id"], region["id"], area["id"], point["id"]


def test_place_hierarchy_coordinates_and_visibility(client, make_user):
    owner = make_user("traveler")
    city, region, area, point = make_directory(owner)
    place = client.get(API + "/places/" + point).json()
    assert [p["id"] for p in place["path"]] == [city, region, area, point]
    assert place["aliases"] == ["The Nook"]
    assert client.get(API + "/search", params={"q": "thenook"}).json()["items"][0]["id"] == point
    private = create(owner, "/places", name="私人收藏点", kind="place", parent_id=area, scope="private")
    assert client.get(API + "/places/" + private["id"]).status_code == 404
    assert not owner.get(API + "/search", params={"q": "私人收藏点"}).json()["items"]
    assert owner.get(API + "/places?scope=private").json()["items"][0]["id"] == private["id"]
    assert (
        owner.post(API + "/questions", json={"body": "能进吗？", "node_id": private["id"]}).status_code == 404
    )
    assert (
        owner.post(API + "/places", json={"kind": "place", "name": "下级", "parent_id": point}).status_code
        == 422
    )
    bounds = {"north": 32, "south": 30, "west": 120, "east": 121}
    items = create(client, "/discovery/search", node_id=city, bounds=bounds)["items"]
    assert [i["id"] for i in items] == [point]
    center = {"lat": 30.9, "lon": 120.6}
    assert create(client, "/discovery/search", center=center, radius_m=10)["items"][0]["distance_m"] == 0
    assert (
        owner.post(
            API + "/discovery/search", json={"center": center, "radius_m": 10, "bounds": bounds}
        ).status_code
        == 422
    )


def test_standalone_nodes_and_private_book(client, make_user):
    owner = make_user("new_visitor")
    area = create(owner, "/places", kind="area", name="岛上展区")
    place = create(owner, "/places", kind="place", name="河岸步道")
    private = create(owner, "/places", kind="place", name="观察点", scope="private")
    assert all(node["parent_id"] is None for node in [area, place, private])
    assert [p["id"] for p in owner.get(API + "/places?kind=parent").json()["items"]] == [area["id"]]
    assert not client.get(API + "/places?scope=private").json()["items"]
    url = API + "/places/" + private["id"]
    assert client.get(url).status_code == 404
    assert owner.patch(url, json={"parent_id": area["id"]}).is_success
    event = create(
        owner,
        "/records",
        kind="review",
        body="今天有新展",
        location_id=private["id"],
        display_location_id=area["id"],
        visibility="public",
        occurred_at=core.now().isoformat(),
    )
    assert owner.delete(url).status_code == 409
    assert owner.patch(url, json={"parent_id": None}).is_success
    assert client.get(API + "/records/" + event["id"]).json()["place"] is None


def test_public_region_only_never_in_exact_place_aggregation(client, make_user):
    writer = make_user("author")
    city, region, area, point = make_directory(writer)
    public = create(
        writer,
        "/records",
        kind="review",
        body="可以借望远镜",
        location_id=point,
        display_location_id=area,
        visibility="public",
        occurred_at=core.now().isoformat(),
    )
    summary = create(writer, "/discovery/search", node_id=city, kind="review")
    assert len(summary["items"]) == 1
    only = summary["items"][0]
    assert only["id"] == area and only["recent_author_count"] == 1
    assert point not in str(only["cover"])
    assert not create(client, "/discovery/search", node_id=point, kind="review")["items"]
    key = {"scope": "records", "q": "望远镜"}
    assert client.get(API + "/search", params=key).json()["items"][0]["id"] == public["id"]
    res = writer.put(
        API + "/records/" + public["id"] + "/audience",
        json={"visibility": "private", "recipient_ids": [], "display_location_id": None},
    )
    assert res.is_success, res.text
    assert not client.get(API + "/search", params=key).json()["items"]
    assert not create(writer, "/discovery/search", node_id=region, kind="review")["items"]


def test_feed_ranks_individual_posts_and_preserves_cursor_across_insertions(client, make_user):
    writer, friend = make_user("writer"), make_user("friend")
    _, _, _, point = make_directory(writer)
    path = "/discovery/feed"
    shared = dict(location_id=point, display_location_id=point, visibility="public")
    review = create(
        writer,
        "/records",
        kind="review",
        body="可以坐下来读书",
        topics=["书店"],
        occurred_at=(core.now() - timedelta(hours=2)).isoformat(),
        **shared,
    )
    note = create(friend, "/records", body="书架上藏了一只橘猫", **shared)
    assert friend.put(f"{API}/favorites/record/{review['id']}").is_success
    hot = create(client, path, node_id=point, sort="hot")["items"]
    assert [card["id"] for card in hot] == [review["id"], note["id"]]
    assert [card["kind"] for card in hot] == ["review", "note"]
    assert [card["author"]["handle"] for card in hot] == ["writer", "friend"]
    assert hot[0]["favorite_count"] == 1 and not hot[0]["favorited"]
    assert create(friend, path, kind="review", q="读书亭")["items"][0]["favorited"]
    assert create(client, path, kind="note", q="橘猫")["items"][0]["id"] == note["id"]
    topic_id = review["topics"][0]["id"]
    assert [c["id"] for c in create(client, path, topic_ids=[topic_id])["items"]] == [review["id"]]
    latest = dict(node_id=point, sort="latest", limit=1)
    first = create(client, path, **latest)
    assert first["items"][0]["id"] == note["id"] and first["next_cursor"]
    new = create(writer, "/records", body="小猫醒了", **shared)
    more = create(client, path, **latest, cursor=first["next_cursor"])
    assert [card["id"] for card in more["items"]] == [review["id"]] and more["next_cursor"] is None
    changed = create(client, path, **latest, cursor=first["next_cursor"], kind="note")
    assert changed["items"][0]["id"] == new["id"]
    assert friend.put(API + "/blocks/" + review["author"]["id"]).is_success
    assert [card["id"] for card in create(friend, path)["items"]] == [note["id"]]


def test_feed_uses_map_center_and_only_disclosed_coordinates(client, make_user):
    writer = make_user("writer")
    city, region, area, first = make_directory(writer)
    path = "/discovery/feed"
    original = {"lat": 30.9, "lon": 120.6}
    moved = {"lat": 30.92, "lon": 120.6}
    second = create(writer, "/places", kind="place", parent_id=city, name="港口", point=moved)["id"]
    for point, label in ((first, "出发"), (second, "到站")):
        create(
            writer, "/records", body=label, location_id=point, display_location_id=point, visibility="public"
        )
    create(writer, "/records", body="个人日记", location_id=first, visibility="private")
    create(
        writer, "/records", body="附近散步", location_id=first, display_location_id=area, visibility="public"
    )
    create(writer, "/records", body="随手拍", location_id=first, visibility="public")
    before = create(client, path, center=original, sort="distance")["items"]
    assert [item["body"] for item in before] == ["出发", "到站"]
    assert before[0]["distance_m"] == 0 and 2200 < before[1]["distance_m"] < 2250
    after = create(client, path, center=moved, sort="distance", radius_m=500)["items"]
    assert len(after) == 1 and after[0]["body"] == "到站" and after[0]["distance_m"] == 0
    assert not create(client, path, node_id=region, center=moved, radius_m=500)["items"]
    region_feed = create(writer, path, node_id=region)
    assert region_feed["range"]["id"] == region
    assert {row["body"] for row in region_feed["items"]} == {"出发", "附近散步"}
    coarse = next(item for item in region_feed["items"] if item["body"] == "附近散步")
    assert coarse["place"]["id"] == area and first not in str(coarse) and "lat" not in coarse["place"]
    assert [item["body"] for item in create(writer, path, node_id=first)["items"]] == ["出发"]
    global_posts = create(writer, path)["items"]
    assert {row["body"] for row in global_posts} == {"出发", "到站", "附近散步", "随手拍"}
    assert next(item for item in global_posts if item["body"] == "随手拍")["place"] is None


def test_nearby_uses_public_points_and_excludes_own_and_blocked_posts(client, make_user):
    reader, author = make_user("reader"), make_user("writer")
    _, _, area, point = make_directory(author)
    path = "/discovery/feed"
    center = {"lat": 30.9, "lon": 120.6}
    nearby = dict(sort="nearby", center=center, radius_m=500)
    for missing in ("center", "radius_m"):
        invalid = {k: v for k, v in nearby.items() if k != missing}
        assert client.post(API + path, json=invalid).status_code == 422
    assert client.post(API + "/discovery/search", json=nearby).status_code == 422

    shared = dict(location_id=point, display_location_id=point, visibility="public")
    mine = create(reader, "/records", body="看见小猫", **shared)
    other = create(author, "/records", body="橘猫在树下", **shared)
    create(author, "/records", body="私人记录", location_id=point, visibility="private")
    create(author, "/records", body="隐藏位置", location_id=point, visibility="public")
    create(
        author, "/records", body="只显示区域", location_id=point, display_location_id=area, visibility="public"
    )
    # Even a friend who can see the shared record should not discover it in a public feed.
    reader_id = mine["author"]["id"]
    invite = create(author, "/friend-requests", target_user_id=reader_id)
    assert reader.put(f"{API}/friend-requests/{invite['id']}/status", json={"status": "accepted"}).is_success
    create(
        author,
        "/records",
        body="仅好友",
        location_id=point,
        display_location_id=point,
        visibility="selected",
        recipient_ids=[reader_id],
    )
    assert {item["id"] for item in create(client, path, **nearby)["items"]} == {mine["id"], other["id"]}
    cards = create(reader, path, **nearby)["items"]
    assert [item["id"] for item in cards] == [other["id"]]
    assert cards[0]["distance_m"] == 0 and "location_id" not in cards[0]
    assert author.put(f"{API}/blocks/{reader_id}").is_success
    assert not create(reader, path, **nearby)["items"]
    assert not create(author, path, **nearby)["items"]


def test_nearby_surfaces_a_quiet_note_even_when_its_neighbor_is_hot(client, make_user):
    writer, fan = make_user("writer"), make_user("reader")
    _, _, _, point = make_directory(writer)
    shared = dict(location_id=point, display_location_id=point, visibility="public")
    quiet = create(
        writer, "/records", body="刚捡到一把钥匙",
        occurred_at=(core.now() - timedelta(minutes=10)).isoformat(), **shared,
    )
    popular = create(writer, "/records", body="晚霞真美", **shared)
    assert fan.put(f"{API}/records/{popular['id']}/like").is_success
    path = "/discovery/feed"
    assert create(client, path, sort="hot")["items"][0]["id"] == popular["id"]
    nearby = create(client, path, sort="nearby", center={"lat": 30.9, "lon": 120.6}, radius_m=500)
    assert [c["id"] for c in nearby["items"]] == [quiet["id"], popular["id"]]


def test_nearby_balances_distance_and_freshness_before_pagination(client, make_user):
    author, fan = make_user("writer"), make_user("reader")
    _, _, _, point = make_directory(author)
    path = "/discovery/feed"
    center = {"lat": 30.9, "lon": 120.6}
    options = dict(sort="nearby", center=center, kind="note")
    now = core.now()

    def publish(site, body, age, **fields):
        return create(
            author,
            "/records",
            body=body,
            visibility="public",
            location_id=site,
            display_location_id=site,
            occurred_at=(now - age).isoformat(),
            **fields,
        )

    field = create(author, "/places", kind="place", name="操场", lat=30.903, lon=120.6)["id"]
    # 500.38 m is outside the selected radius even though the UI displays a rounded 500 m.
    gate = create(author, "/places", kind="place", name="北门", lat=30.9045, lon=120.6)["id"]
    older = publish(point, "前天的彩虹", timedelta(days=2))
    assert fan.put(f"{API}/favorites/record/{older['id']}").is_success
    publish(point, "猫趴在长椅上", timedelta(hours=1))
    publish(point, "门口的小摊", timedelta(minutes=2), kind="review")
    song = publish(field, "来唱歌", timedelta(minutes=1), topics=["唱歌"])
    publish(gate, "花开了", timedelta(minutes=1))
    first = create(client, path, **options, radius_m=500, limit=2)
    assert [(c["body"], c["distance_m"]) for c in first["items"]] == [("猫趴在长椅上", 0), ("来唱歌", 334)]
    more = create(client, path, **options, radius_m=500, cursor=first["next_cursor"])
    assert [c["id"] for c in more["items"]] == [older["id"]] and more["next_cursor"] is None
    wider = create(client, path, **options, radius_m=1000, cursor=first["next_cursor"])
    assert [c["body"] for c in wider["items"]] == ["猫趴在长椅上", "来唱歌", "花开了", "前天的彩虹"]
    filtered = create(client, path, **options, radius_m=500, topic_ids=[song["topics"][0]["id"]])
    assert [item["id"] for item in filtered["items"]] == [song["id"]]


def test_viewport_hot_feed_mixes_fresh_notes_and_distinct_places_before_paging(client, make_user):
    writer, fan = make_user("writer"), make_user("reader")
    _, _, _, first = make_directory(writer)
    second = create(writer, "/places", kind="place", name="宿舍楼", lat=30.901, lon=120.6)["id"]
    third = create(writer, "/places", kind="place", name="体育馆", lat=30.902, lon=120.6)["id"]
    path = "/discovery/feed"
    bounds = {"north": 30.905, "south": 30.895, "west": 120.59, "east": 120.61}
    for hours, site in enumerate([first, first, third], start=1):
        review = create(
            writer,
            "/records",
            body=f"探店{hours}",
            kind="review",
            visibility="public",
            location_id=site,
            display_location_id=site,
            occurred_at=(core.now() - timedelta(hours=hours)).isoformat(),
        )
        assert fan.put(f"{API}/favorites/record/{review['id']}").is_success
    create(
        writer, "/records", body="楼下有猫", visibility="public", location_id=second, display_location_id=second
    )
    unbounded = create(client, path, sort="hot")
    assert [c["body"] for c in unbounded["items"]] == ["探店1", "探店2", "探店3", "楼下有猫"]
    start = create(client, path, sort="hot", bounds=bounds, limit=2)
    assert [c["body"] for c in start["items"]] == ["探店1", "楼下有猫"]
    end = create(client, path, sort="hot", bounds=bounds, cursor=start["next_cursor"])
    assert [c["body"] for c in end["items"]] == ["探店3", "探店2"] and end["next_cursor"] is None
    narrower = create(client, path, sort="hot", bounds={**bounds, "north": 30.9005})
    assert [c["body"] for c in narrower["items"]] == ["探店1", "探店2"]


def test_feed_pending_questions_respect_area_visibility_and_answers(client, make_user):
    asker, helper = make_user("asker"), make_user("helper")
    _, region, _, point = make_directory(asker)
    path = "/discovery/feed"
    create(asker, "/questions", node_id=region, body="展区周二开门吗？")
    open_question = create(asker, "/questions", node_id=point, body="能带宠物吗？", topics=["宠物友好"])
    answered = create(asker, "/questions", node_id=point, body="有插座吗？")
    create(helper, f"/questions/{answered['id']}/answers", body="有")
    closed = create(asker, "/questions", node_id=point, body="有洗手间吗？")
    assert asker.put(f"{API}/questions/{closed['id']}/status", json={"status": "closed"}).is_success
    assert not create(client, path, sort="hot")["items"]
    assert len(create(client, path, node_id=region, sort="pending")["items"]) == 2
    nearby = dict(center={"lat": 30.9, "lon": 120.6}, radius_m=100, sort="unanswered")
    questions = create(client, path, **nearby)["items"]
    assert len(questions) == 1 and questions[0]["kind"] == "question"
    assert questions[0]["id"] == open_question["id"] and questions[0]["distance_m"] == 0
    assert helper.put(API + "/blocks/" + open_question["author"]["id"]).is_success
    assert not create(helper, path, sort="pending")["items"]


def test_directory_merge_preserves_links_and_rechecks_visible_region(client, make_user):
    owner, admin = make_user("reader"), make_user("curator")
    admin_id = admin.get(API + "/me").json()["id"]
    with core.SessionLocal.begin() as db:
        db.get(core.User, admin_id).role = "admin"
    city, _, area, old = make_directory(owner)
    new = create(owner, "/places", name="海岸图书屋", kind="place", parent_id=city)["id"]
    correction = create(owner, "/places/" + old + "/corrections", body="与海岸图书屋重复")
    for place_id in (old, new):
        assert owner.put(API + "/favorites/place/" + place_id).is_success
        assert owner.put(API + "/subscriptions/places/" + place_id).is_success
    assert admin.put(API + "/favorites/place/" + old).is_success
    record = create(
        owner,
        "/records",
        kind="review",
        body="读书的一天",
        location_id=old,
        display_location_id=area,
        visibility="public",
        occurred_at=core.now().isoformat(),
    )
    question = create(owner, "/questions", node_id=old, body="周末有人吗？")
    merge = {"source_id": old, "target_id": new}
    assert owner.post(API + "/admin/places/merge", json=merge).status_code == 403
    assert create(admin, "/admin/places/merge", **merge)["id"] == new
    assert client.get(API + "/places/" + old).json()["id"] == new
    assert client.get(API + "/questions/" + question["id"]).json()["place"]["id"] == new
    assert (
        client.get(API + "/search", params={"q": "The Nook", "scope": "all"}).json()["items"][0]["scope"]
        == "places"
    )
    assert owner.get(API + "/records/" + record["id"]).json()["display_location_id"] is None
    for viewer in (admin, owner):
        saved = viewer.get(API + "/favorites?kind=place").json()["items"]
        assert [row["target_id"] for row in saved] == [new]
    subscribed = owner.get(API + "/subscriptions").json()["items"]
    assert [item["node_id"] for item in subscribed] == [new]
    edits = API + "/admin/places/corrections"
    assert admin.get(edits).json()["items"][0]["place"]["id"] == new
    assert admin.put(edits + "/" + correction["id"]).is_success
    assert not admin.get(edits).json()["items"]


def test_location_questions_and_feedback(client, make_user):
    asker = make_user("asking")
    first, second = make_user("first"), make_user("second")
    city, region, area, point = make_directory(asker)
    assert first.put(API + "/subscriptions/places/" + region).is_success
    create(asker, "/questions", node_id=region, body="园区能过夜吗？")
    body = {"node_id": point, "body": "附近好停车吗？", "topics": [{"name": "自驾"}]}
    headers = {"Idempotency-Key": "one-question"}
    submitted = asker.post(API + "/questions", json=body, headers=headers)
    qid = submitted.json()["id"]
    assert asker.post(API + "/questions", json=body, headers=headers).json()["id"] == qid
    assert asker.post(API + "/questions", json={**body, "body": "不同"}, headers=headers).status_code == 409
    assert len(client.get(API + "/questions", params={"node_id": city}).json()["items"]) == 2
    url = "/questions/" + qid
    answers = url + "/answers"
    assert asker.post(API + answers, json={"body": "自己的答案"}).status_code == 403
    a1 = create(first, answers, body="对面有一个车库。", source="亲自体验")
    a2 = create(second, answers, body="有地下停车场。")
    notices = asker.get(API + "/notifications").json()["items"]
    assert any(item["path"] == url + "#answer-" + a1["id"] for item in notices)
    assert not asker.get(API + url).json()["can_edit_body"]
    matches = client.get(
        API + "/search", params={"scope": "questions", "node_id": region, "q": "车库"}
    ).json()["items"]
    assert len(matches) == 1 and matches[0]["answer_count"] == 2
    assert matches[0]["matched_answer_ids"] == [a1["id"]]
    assert not create(client, "/discovery/search", node_id=point, sort="unanswered")["items"]
    assert asker.patch(API + url, json={"body": "替换问题"}).status_code == 409
    assert create(asker, url + "/notes", body="主要想了解下午")["notes"][0]["body"] == "主要想了解下午"
    for item in (a1, a2):
        endpoint = API + "/answers/" + item["id"] + "/helpful"
        assert second.put(endpoint).status_code == 403
        assert asker.put(endpoint).json()["helpful"]
        assert asker.put(endpoint).json()["helpful"]
    assert first.get(API + "/questions?scope=answered").json()["helpful_count"] == 1
    answer_url = API + "/answers/" + a1["id"]
    future = (core.now() + timedelta(days=2)).date().isoformat()
    assert first.patch(answer_url, json={"observed_date": future}).status_code == 422
    assert first.patch(answer_url, json={"body": a1["body"]}).json()["helpful"]
    assert not first.patch(answer_url, json={"body": "车库暂时关闭"}).json()["helpful"]
    assert first.get(API + "/questions?scope=answered").json()["helpful_count"] == 0
    assert first.put(API + "/blocks/" + second.get(API + "/me").json()["id"]).is_success
    assert first.get(API + url).json()["answer_count"] == 1
    assert not first.get(API + "/questions", params={"q": "地下停车场"}).json()["items"]
    assert client.get(API + url).json()["answer_count"] == 2


def test_question_deadline_and_close_before_concurrent_answers(make_user, monkeypatch):
    from app.modules.places import questions

    asker, other = make_user("asking"), make_user("other")
    city = create(asker, "/places", name="雨城", kind="city")
    due = core.now() + timedelta(hours=1)
    question = create(asker, "/questions", node_id=city["id"], body="明天有车吗？", due_at=due.isoformat())
    endpoint = API + "/questions/" + question["id"]
    monkeypatch.setattr(questions, "now", lambda: due + timedelta(hours=1))
    assert other.get(endpoint).json()["status"] == "expired"
    assert other.post(endpoint + "/answers", json={"body": "已过期"}).status_code == 409
    assert asker.put(endpoint + "/status", json={"status": "open", "due_at": None}).json()["status"] == "open"
    with ThreadPoolExecutor(max_workers=2) as pool:
        close = pool.submit(asker.put, endpoint + "/status", json={"status": "closed"})
        writing = pool.submit(other.post, endpoint + "/answers", json={"body": "我去打听了"})
    assert close.result().is_success
    assert writing.result().status_code in (201, 409)
    assert other.get(endpoint).json()["status"] == "closed"
    assert other.post(endpoint + "/answers", json={"body": "已结束"}).status_code == 409


def test_sample_journals_use_local_times_on_the_last_complete_day():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.samples import journal_schedule

    zone = ZoneInfo("Asia/Shanghai")
    for hour, expected in [(2, 11), (14, 11), (21, 12)]:
        instant = datetime(2026, 9, 12, hour, tzinfo=zone)
        for _, index, entry, occurred in journal_schedule(instant):
            assert occurred <= instant
            local = occurred.astimezone(zone)
            assert local.day == (expected if index else expected - 1)
            assert local.strftime("%H:%M") == entry.at


def test_sample_trails_use_only_elapsed_time():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.samples import SHARED_TRAILS, shared_schedule, trail_schedule

    zone = ZoneInfo("Asia/Shanghai")
    for hour in (0, 7, 12, 14, 23):
        instant = datetime(2026, 1, 1, hour, 15, tzinfo=zone)
        entries = list(trail_schedule(instant))
        assert all(when <= instant for when, *_ in entries)
        today = [when for when, *_ in entries if when.astimezone(zone).date() == instant.date()]
        assert len(today) >= 3 and today == sorted(set(today))
        for handle in SHARED_TRAILS:
            shared = list(shared_schedule(instant, handle))
            assert all(when <= instant for _, when in shared)
            today = [when for _, when in shared if when.astimezone(zone).date() == instant.date()]
            assert len(today) >= 3 and today == sorted(set(today))


def test_sample_data_is_optional_and_reusable(client, make_user, monkeypatch):
    from collections import defaultdict
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.samples import DEMO_ID, JOURNALS, TRAIL_ID, populate

    monkeypatch.setenv("TRACE_SAMPLE", "1")

    with core.SessionLocal.begin() as db:
        populate(db)
    with core.SessionLocal.begin() as db:
        populate(db)
        assert db.query(core.User).count() == 44
        assert db.query(core.Place).filter_by(kind="place", scope="public").count() == 156
        assert db.query(core.Place).filter_by(kind="place", scope="private", owner_id=DEMO_ID).count() == 4
        public = db.query(core.Record).filter_by(visibility="public").all()
        assert len(public) == 271
        assert sorted(len(r.media_ids) for r in public if len(r.media_ids) > 1) == [3, 4, 4, 5]
        assert sum(r.expires_at is None for r in public) == 268
        notes = [r for r in public if r.kind == "note"]
        assert len(notes) == 218 and sum(bool(r.media_ids) for r in notes) == 105
        authors = {u.id for u in db.query(core.User) if u.avatar_id and u.password_hash != "!"}
        assert len(authors) == 44
        assert authors == {r.author_id for r in public}
    feed = create(client, "/discovery/feed")["items"]
    assert {item["kind"] for item in feed[:4]} == {"note", "review"}
    assert len({item["author"]["id"] for item in feed[:4]}) == 4
    assert all(feed[0][key] for key in ("like_count", "favorite_count", "comment_count"))
    for photo in (feed[0]["media_ids"][0], feed[0]["author"]["avatar_id"]):
        assert client.get(API + "/media/" + photo).is_success
    questions = client.get(API + "/questions?limit=100").json()["items"]
    assert len(questions) == 18
    assert sum(item["answer_count"] for item in questions) == 10
    assert len(create(client, "/mates/search", limit=100)["items"]) == 44
    meals = create(client, "/mates/search", meals_only=True, limit=100)["items"]
    assert len(meals) == 18
    assert all(m["meal_type"] and m["mode"] == "offline" for m in meals)
    assert any(m["node"] and m["windows"] and m["preferences"] for m in meals)
    assert len(create(client, "/mates/search", q="江西菜")["items"]) >= 2
    member = make_user("new_member")
    create(member, "/questions/" + questions[0]["id"] + "/answers", body="我的体验")
    login = {"handle": "example_mian", "password": "Trace-Test1234"}
    assert client.post(API + "/auth/login", json=login).status_code == 401

    monkeypatch.delenv("TRACE_SAMPLE", raising=False)
    assert client.post(API + "/auth/demo").status_code == 404
    monkeypatch.setenv("TRACE_SAMPLE", "1")
    assert client.get(API + "/config").json()["demo_enabled"]
    demo = create(client, "/auth/demo")
    assert demo["id"] == DEMO_ID and demo["display_name"] == "微小派"
    rooms = client.get(API + "/conversations").json()["items"]
    lunch = [row for row in rooms if row["user"]["handle"] == "after_rain"]
    assert len(lunch) == 1
    url = API + "/conversations/" + lunch[0]["id"] + "/messages"
    card = client.get(url).json()["meal"]
    assert card["status"] == "pending" and card["sender_id"] == lunch[0]["user"]["id"]
    local = datetime.fromisoformat(card["starts_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
    assert local.weekday() < 5 and local.strftime("%H:%M") == "12:10"
    assert member.get(url).status_code == 404
    groups = client.get(API + "/groups").json()["items"]
    assert {g["name"] for g in groups} == {"恋人", "朋友", "亲人"}
    people = client.get(API + "/friends").json()["items"]
    friends = {u["id"] for u in people}
    partner = next(u for u in people if u["handle"] == "linwan")
    assert partner["display_name"] == "肥小丸"
    assert next(g for g in groups if g["name"] == "恋人")["member_ids"] == [partner["id"]]
    assert len(friends) == 6
    assert friends == {u for g in groups for u in g["member_ids"]}
    mine = client.get(API + "/records?scope=mine&limit=100").json()["items"]
    assert {r["visibility"] for r in mine} == {"public", "private", "selected"}
    assert {u for r in mine for u in r["recipient_ids"]} == friends
    assert any(r["id"] == TRAIL_ID and r["visibility"] == "private" for r in mine)
    assert member.get(API + "/records/" + TRAIL_ID).status_code == 404
    life = client.get(API + "/me/life").json()["items"]
    assert {r["place"]["city"] for r in life if r["place"]} == {"武汉", "长沙", "南昌"}
    assert sum(bool(r["duration_minutes"]) for r in life) >= 25
    moments = client.get(API + "/pair-days/" + partner["id"]).json()["moments"]
    mine_here = {r["place_id"] for r in moments if r["author_id"] == DEMO_ID}
    theirs = {r["place_id"] for r in moments if r["author_id"] == partner["id"]}
    assert mine_here & theirs and {"pat", "sticker"} <= {m["reaction"] for m in moments}
    inbox = client.get(API + "/records?scope=inbox&limit=100").json()["items"]
    assert len(inbox) == 66
    originals = {entry.text for key, entries in JOURNALS.items() if key != demo["handle"] for entry in entries}
    assert sum(r["body"] in originals for r in inbox) == 24
    assert {r["author"]["id"] for r in inbox} == friends
    for friend in friends:
        params = {"scope": "inbox", "date": inbox[0]["occurred_at"][:10], "author_id": friend}
        route = client.get(API + "/records/day", params=params).json()
        assert len(route["segments"]) == 1 and len(route["segments"][0]) >= 3
        assert all(item["media_ids"] for item in route["items"])
        visits = defaultdict(set)
        for row in inbox:
            if row["author"]["id"] == friend:
                visits[row["place"]["id"]].add(row["occurred_at"][:10])
        assert sum(len(days) > 1 for days in visits.values()) >= 3
    shared = API + "/media/" + inbox[0]["media_ids"][0]
    assert client.get(shared).is_success
    assert member.get(shared).status_code == 404


def test_existing_demo_gets_nearby_notes_only_once(client, monkeypatch):
    from app import samples

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with core.SessionLocal.begin() as db, monkeypatch.context() as legacy:
        legacy.setattr(samples, "_seed_nearby", lambda *_: None)
        samples.populate(db)
        original = {row.id for row in db.query(core.Record)}
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        added = {row.id for row in db.query(core.Record)} - original

    feed = create(
        client, "/discovery/feed", kind="note", sort="distance",
        center={"lat": 30.5871, "lon": 114.2918}, radius_m=1000, limit=100,
    )["items"]
    nearby = [row for row in feed if row["id"] in added]
    assert len(nearby) == len(added) == 12
    assert len({row["place"]["id"] for row in nearby if row["distance_m"] <= 500}) == 10
    assert all(row["like_count"] == 0 and row["author"]["handle"].startswith("example_") for row in nearby)
    assert client.get(API + "/media/" + nearby[0]["media_ids"][0]).is_success

    with core.SessionLocal.begin() as db:
        db.get(core.Record, samples.NEARBY_ID).status = "deleted"
        db.get(core.Record, nearby[-1]["id"]).body = "改过的日常"
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert {row.id for row in db.query(core.Record)} == original | added
        assert db.get(core.Record, samples.NEARBY_ID).status == "deleted"
        assert db.get(core.Record, nearby[-1]["id"]).body == "改过的日常"


def test_campus_preview_upgrades_existing_demo_without_claiming_a_visitors_handle(client, make_user, monkeypatch):
    from app import samples

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    monkeypatch.setattr(samples, "CAMPUS_FILE", samples.CAMPUS_FILE.with_name("campus.json"))
    with core.SessionLocal.begin() as db, monkeypatch.context() as legacy:
        legacy.setattr(samples, "_seed_campus", lambda *_: None)
        samples.populate(db)
        original = {row.id for row in db.query(core.Record)}
    assert client.get(API + "/config").json()["nearby_demo"] is None
    visitor = make_user("orange_tutor").get(API + "/me").json()
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        added = {row.id for row in db.query(core.Record)} - original
    site = client.get(API + "/config").json()["nearby_demo"]
    assert site["name"] == "青柠广场"
    center = {"lat": site["lat"], "lon": site["lon"]}
    assert core.distance_m(center["lat"], center["lon"], 30.50120, 114.40050) < 5
    matches = client.get(API + "/places", params={"q": "青柠小广场"}).json()["items"]
    assert [place["name"] for place in matches[0]["path"]] == ["武汉", "洪山区", "江城大学", "青柠广场"]
    opts = dict(kind="note", sort="nearby", center=center, limit=100)
    close = create(client, "/discovery/feed", radius_m=500, **opts)["items"]
    assert close[0]["place"]["id"] == matches[0]["id"] and close[0]["distance_m"] == 0
    assert close[0]["comment_count"] and close[0]["media_ids"]
    assert {"晴川教学楼", "一食堂", "星野草坪"} <= {row["place"]["name"] for row in close}
    assert len(added.intersection(row["id"] for row in close if not row["expires_at"])) == 18
    wide = create(client, "/discovery/feed", radius_m=1000, **opts)["items"]
    posts = [row for row in wide if row["id"] in added]
    assert len(added) == 32 and len(posts) == 29
    assert close[0]["relay"]["photos"] == close[0]["relay"]["contributors"] == 4
    album = client.get(API + "/relays/" + close[0]["relay"]["id"]).json()
    assert len(album["items"]) == 4 and album["place_id"] == matches[0]["id"]
    assert sorted(row["share_duration"] for row in posts if row["expires_at"]) == ["24h", "2h", "2h"]
    assert len({row["place"]["id"] for row in posts}) == 26
    assert any(row["place"]["name"] == "大学城图书馆" and row["distance_m"] > 500 for row in posts)
    authors = {row["author"]["id"] for row in posts}
    assert len(authors) == 8 and visitor["id"] not in authors
    with core.SessionLocal.begin() as db:
        db.get(core.Record, close[0]["id"]).status = "deleted"
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert {row.id for row in db.query(core.Record)} == original | added
        assert db.get(core.Record, close[0]["id"]).status == "deleted"
    monkeypatch.delenv("TRACE_SAMPLE")
    assert client.get(API + "/config").json()["nearby_demo"] is None


def test_existing_demo_adds_only_private_trails_once(monkeypatch):
    from collections import defaultdict
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from app import samples

    zone = ZoneInfo("Asia/Shanghai")
    instant = datetime(2026, 1, 4, 15, 0, tzinfo=zone).astimezone(UTC)
    monkeypatch.setattr(samples, "now", lambda: instant)
    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with core.SessionLocal.begin() as db, monkeypatch.context() as legacy:
        legacy.setattr(samples, "_seed_trails", lambda *_: None)
        samples.populate(db)
        original = {r.id for r in db.query(core.Record)}
        assert db.get(core.Record, samples.TRAIL_ID) is None

    monkeypatch.setenv("TRACE_SAMPLE", "0")
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.Record, samples.TRAIL_ID) is None
    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        rows = db.query(core.Record).all()
        added = [r for r in rows if r.id not in original]
        assert len(rows) == len(original) + len(added)
        assert len(added) == sum(len(entries) for entries in samples.TRAILS.values())
        assert all(r.author_id == samples.DEMO_ID and r.visibility == "private" for r in added)
        assert all(r.location_id and not r.display_location_id for r in added)
        today = instant.astimezone(zone).date()
        days = defaultdict(set)
        for row in added:
            day = core.utc(row.occurred_at).astimezone(zone).date()
            if day >= today - timedelta(days=6):
                days[row.location_id].add(day)
        assert sum(today in dates for dates in days.values()) >= 3
        assert sum(len(dates) >= 2 for dates in days.values()) >= 3
        db.get(core.Record, samples.TRAIL_ID).status = "deleted"
        edited = next(r for r in added if r.id != samples.TRAIL_ID)
        edited.body = "这是我修改过的内容"
        edited_id = edited.id

    monkeypatch.setattr(samples, "now", lambda: instant + timedelta(days=1))
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.query(core.Record).count() == len(rows)
        assert db.get(core.Record, samples.TRAIL_ID).status == "deleted"
        assert db.get(core.Record, edited_id).body == "这是我修改过的内容"


def test_profile_upgrade_preserves_visitors_revocations_and_edits(make_user, monkeypatch):
    from datetime import UTC, datetime

    from app import samples
    from app.modules.records import revoke_pair
    from app.modules.social.relationships import cleanup_friends

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    instant = datetime(2026, 1, 4, 7, tzinfo=UTC)
    monkeypatch.setattr(samples, "now", lambda: instant)
    with core.SessionLocal.begin() as db:
        samples._seed_original(db)
    visitor = make_user("linwan")
    with core.SessionLocal.begin() as db, monkeypatch.context() as legacy:
        legacy.setattr(samples, "_seed_shared_trails", lambda *_: None)
        samples.populate(db)
        users = {user.handle: user for user in db.query(core.User)}
        users["trace_demo"].display_name = "江小满"
        users["linwan"].display_name = "林晚"
        users["linwan_2"].display_name = "林晚"
        author = users["linwan_2"].id
        former = users["chunxiao"].id
        revoked = users["yuwan"].id
        cleanup_friends(db, samples.DEMO_ID, former)
        revoke_pair(db, samples.DEMO_ID, revoked)
        original = {row.id for row in db.query(core.Record)}

    monkeypatch.setenv("TRACE_SAMPLE", "0")
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.User, samples.DEMO_ID).display_name == "江小满"
        assert db.get(core.Record, samples.SHARED_TRAIL_ID) is None
    monkeypatch.setenv("TRACE_SAMPLE", "1")
    instant += timedelta(days=2)
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.User, samples.DEMO_ID).display_name == "微小派"
        assert db.get(core.User, author).display_name == "肥小丸"
        added = {row.id: row for row in db.query(core.Record) if row.id not in original}
        assert samples.SHARED_TRAIL_ID in added
        assert all(
            row.visibility == "selected" and row.author_id not in {former, revoked} for row in added.values()
        )
        assert sum(row.author_id == author for row in added.values()) == 12
        grants = db.query(samples.Recipient).filter(samples.Recipient.record_id.in_(added)).all()
        assert len(grants) == len(added) and all(row.user_id == samples.DEMO_ID for row in grants)
        added[samples.SHARED_TRAIL_ID].status = "deleted"
        db.get(core.User, samples.DEMO_ID).display_name = "自己的昵称"
        db.get(core.User, author).display_name = "林晚"
    instant += timedelta(days=1)
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.User, samples.DEMO_ID).display_name == "自己的昵称"
        assert db.get(core.User, author).display_name == "林晚"
        assert db.get(core.Record, samples.SHARED_TRAIL_ID).status == "deleted"
        assert {row.id for row in db.query(core.Record)} == original | added.keys()
    assert visitor.get(API + "/me").json()["display_name"] == "林晚"


def test_life_upgrade_preserves_revocations_and_does_not_refresh_timed_posts(monkeypatch):
    from datetime import UTC, datetime

    from app import samples
    from app.modules.records import revoke_pair

    instant = datetime(2026, 1, 5, 10, tzinfo=UTC)
    monkeypatch.setattr(samples, "now", lambda: instant)
    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with core.SessionLocal.begin() as db, monkeypatch.context() as legacy:
        legacy.setattr(samples, "_seed_life", lambda *_: None)
        legacy.setattr(samples, "_seed_campus_moments", lambda *_: None)
        samples.populate(db)
        partner = db.query(core.User).filter_by(handle="linwan").one()
        revoke_pair(db, samples.DEMO_ID, partner.id)
        entry = db.query(core.Record).filter_by(author_id=samples.DEMO_ID, body=samples.TRAILS[2][0].text).one()
        entry.version += 1
        changed = entry.id
        before = {r.id for r in db.query(core.Record)}
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.Record, changed).duration_minutes is None
        new = [r for r in db.query(core.Record) if r.id not in before]
        assert all(r.visibility != "selected" for r in new)
        assert {core.utc(r.occurred_at).year for r in new if r.visibility == "private"} == {2024, 2025}
        deadlines = {r.id: r.expires_at for r in new if r.expires_at}
        assert len(deadlines) == 3
        db.get(core.Record, samples.LIFE_ID).status = "deleted"
    instant += timedelta(days=10)
    with core.SessionLocal.begin() as db:
        samples.populate(db)
        assert db.get(core.Record, samples.LIFE_ID).status == "deleted"
        assert len(before) + len(new) == db.query(core.Record).count()
        assert {r.id: r.expires_at for r in db.query(core.Record) if r.expires_at} == deadlines


def test_sample_import_skips_existing_installation(client, make_user, monkeypatch):
    from app.samples import populate

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    make_user("trace_demo")
    with core.SessionLocal.begin() as db:
        populate(db)
    assert not create(client, "/discovery/search")["items"]
    assert client.post(API + "/auth/demo").status_code == 404


def test_original_samples_upgrade_without_taking_over_visitors(client, make_user, monkeypatch):
    from app.samples import DEMO_ID, _seed_original, populate

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with core.SessionLocal.begin() as db:
        _seed_original(db)
        original = {r.id for r in db.query(core.Record)}
    visitor = make_user("trace_demo")
    before = visitor.get(API + "/me").json()
    with core.SessionLocal.begin() as db:
        populate(db)
        assert original.issubset({r.id for r in db.query(core.Record)})
        assert db.query(core.User).count() == 45
    assert visitor.get(API + "/me").json() == before
    assert create(client, "/auth/demo")["id"] == DEMO_ID != before["id"]
