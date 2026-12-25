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


def test_sample_data_is_optional_and_reusable(client, make_user):
    from app.samples import populate

    with core.SessionLocal.begin() as db:
        populate(db)
    with core.SessionLocal.begin() as db:
        populate(db)
    places = create(client, "/discovery/search")["items"]
    photos = [item["cover"]["media_ids"][0] for item in places if item["cover"]]
    assert len(photos) == len(set(photos)) == 9
    assert client.get(API + "/media/" + photos[0]).is_success
    questions = client.get(API + "/questions").json()["items"]
    assert len(questions) == 3
    assert sum(item["answer_count"] for item in questions) == 2
    assert len(create(client, "/mates/search")["items"]) == 5
    member = make_user("new_member")
    create(member, "/questions/" + questions[0]["id"] + "/answers", body="我的体验")
    login = {"handle": "example_mian", "password": "Trace-Test1234"}
    assert client.post(API + "/auth/login", json=login).status_code == 401


def test_sample_import_skips_existing_installation(client, make_user):
    from app.samples import populate

    make_user("existing_user")
    with core.SessionLocal.begin() as db:
        populate(db)
    assert not create(client, "/discovery/search")["items"]
