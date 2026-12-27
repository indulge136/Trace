from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from app.core import Place, SessionLocal, User, now
from sqlalchemy import select

BASE = "/api/v1/visits"


def test_route_recommendations(setup):
    a, b, c, data = setup
    with SessionLocal.begin() as db:
        db.add_all(
            [
                Place(id="start", kind="place", name="书店", lat=30.6081, lon=114.2653),
                Place(id="end", kind="place", name="咖啡", lat=30.5902, lon=114.2958),
                Place(
                    id="hidden",
                    kind="place",
                    name="私人",
                    scope="private",
                    lat=30.6,
                    lon=114.28,
                ),
                Place(id="missing", kind="place", name="无坐标"),
            ]
        )
    far = ok(write(a, "", data=data))
    first = ok(write(a, "", data={**data, "place_id": "start"}))
    last = ok(write(c, "", data={**data, "place_id": "end"}))
    params = {"start_id": "start", "end_id": "end", "radius": 300}

    def search(user, **extra):
        return write(user, "/route", data={**params, **extra})

    result = ok(search(b))
    assert len(result["path"]) > 2
    assert result["path"][0] == [30.6081, 114.2653]
    assert result["path"][-1] == [30.5902, 114.2958]
    assert [i["id"] for i in result["items"]] == [first["id"], last["id"]]
    assert result["items"][0]["distance_m"] == 0
    assert far["id"] not in str(result)
    assert [i["id"] for i in ok(search(a))["items"]] == [last["id"]]
    one = ok(search(b, limit=1))
    assert (
        ok(search(b, limit=1, cursor=one["next_cursor"]))["items"][0]["id"]
        == last["id"]
    )
    assert ok(search(b, q="不存在"))["items"] == []
    assert search(b, end_id="start").status_code == 422
    assert search(b, end_id="hidden").status_code == 404
    assert search(b, end_id="missing").status_code == 422
    assert search(b, radius=99999).status_code == 422
    reverse = ok(search(b, start_id="end", end_id="start"))
    assert [i["id"] for i in reverse["items"]] == [last["id"], first["id"]]
    ok(act(b, first, "claim", {"independent": True}))
    assert ok(search(c))["items"] == []
    ok(act(b, ok(b.get(BASE + "/" + first["id"])), "release"))
    assert [i["id"] for i in ok(search(b))["items"]] == [last["id"]]


def test_wuhan_demo_route_finds_intermediate_cafe(setup):
    a, b, _, data = setup
    with SessionLocal.begin() as db:
        db.add_all(
            [
                Place(
                    id="theater",
                    kind="place",
                    name="江汉路小剧场",
                    lat=30.5823,
                    lon=114.2896,
                ),
                Place(
                    id="street",
                    kind="place",
                    name="武汉天地街区",
                    lat=30.6092,
                    lon=114.3106,
                ),
                Place(
                    id="cafe",
                    kind="place",
                    name="青苔花房咖啡",
                    lat=30.5902,
                    lon=114.2958,
                ),
                Place(id="outside", kind="place", name="外地", lat=32.0, lon=118.0),
            ]
        )
    ok(write(a, "", data={**data, "place_id": "cafe"}))
    params = {"start_id": "theater", "end_id": "street", "radius": 500}
    result = ok(write(b, "/route", data=params))
    assert 3500 < result["length_m"] < 5500
    assert result["items"][0]["distance_m"] < 500
    assert write(b, "/route", data={**params, "end_id": "outside"}).status_code == 422


def test_route_distance_uses_bends_and_segment_interiors():
    from app.modules.visits.routing import offset

    path = [(30.5, 114.3), (30.51, 114.3), (30.51, 114.31)]
    distance, progress = offset(path, (30.505, 114.3))
    assert distance == 0 and 550 < progress < 560
    assert offset(path, (30.505, 114.305))[0] > 450


def test_neutral_threshold_and_content(setup):
    a, b, c, data = setup
    data["questions"][0]["type"] = "queue"
    data["max_wait_minutes"] = 20
    t = started(a, b, data)
    assert "max_wait_minutes" not in t
    assert ok(a.get(BASE + "/" + t["id"]))["max_wait_minutes"] == 20
    assert write(c, "", data={**data, "title": "必须给五星好评"}).status_code == 422
    assert write(c, "", data={**data, "title": "请偷拍顾客的照片"}).status_code == 422


def test_decision_metrics_exclude_pending_cancelled_and_late_edits(setup, monkeypatch):
    from app.modules.visits import router
    from app.modules.visits.metrics import summarize

    a, b, _, data = setup
    cancelled = ok(write(a, "", data=data))
    ok(act(a, cancelled, "cancel"))
    ok(write(a, "", data=data))  # An unclaimed order still counts.
    t = started(a, b, data)
    t = ok(act(b, t, "reports", answer(t)))
    t = ok(act(a, t, "review", {"action": "accept"}))
    t = ok(act(a, t, "decision", {"choice": "change"}, method="PUT"))
    with SessionLocal() as db:
        assert summarize(db, now())["eligible"] == 0
    later = now() + timedelta(days=3)
    monkeypatch.setattr(router, "now", lambda: later)
    ok(act(a, t, "decision", {"choice": "unsure"}, method="PUT"))
    with SessionLocal() as db:
        stats = summarize(db, later)
    assert stats["eligible"] == 2
    assert stats["choices"]["change"] == stats["choices"]["missing"] == 1
    assert stats["choices"]["unsure"] == 0
    assert stats["useful_rate"] == stats["on_time_rate"] == 0.5


def test_exact_observation_and_reopening_boundaries(setup, monkeypatch):
    from app.modules.visits import router
    from app.modules.visits.worker import scan

    a, b, c, data = setup
    start = now() + timedelta(minutes=10)
    end = start + timedelta(minutes=45)
    data.update(starts_at=start.isoformat(), ends_at=end.isoformat())
    t = ok(write(a, "", data=data))
    t = ok(act(b, t, "claim", {"independent": True}))
    monkeypatch.setattr(router, "now", lambda: start - timedelta(seconds=1))
    assert act(b, t, "check-in").status_code == 409
    scan(start + timedelta(minutes=15))
    t = ok(a.get(BASE + "/" + t["id"]))
    assert t["status"] == "open"
    monkeypatch.setattr(router, "now", lambda: end - timedelta(minutes=15))
    assert act(c, t, "claim", {"independent": True}).status_code == 409
    assert ok(a.get(BASE + "/" + t["id"]))["status"] == "expired"
    assert ok(a.get(BASE + "/wallet"))["available"] == 100
    monkeypatch.setattr(router, "now", lambda: start)
    t = started(a, c, data)
    payload = answer(t)
    payload["answers"][0]["observed_at"] = end.isoformat()
    monkeypatch.setattr(router, "now", lambda: end)
    assert act(c, t, "reports", payload).status_code == 422
    payload["answers"][0].update(
        observed_at=(end - timedelta(seconds=1)).isoformat(), source="no_photo"
    )
    t = ok(act(c, t, "reports", payload))
    t = ok(
        act(
            a,
            t,
            "review",
            {
                "action": "request_revision",
                "reason": "具体方位",
                "question_ids": ["q1"],
            },
        )
    )
    scan(end + timedelta(hours=2))
    assert ok(a.get(BASE + "/" + t["id"]))["status"] == "disputed"


def test_visit_pins_only_use_visible_public_place_photos(setup):
    from app.core import Block, MediaAsset, Record

    a, b, c, data = setup
    ok(write(a, "", data=data))
    viewer = ok(b.get("/api/v1/me"))["id"]
    author = ok(c.get("/api/v1/me"))["id"]

    def photo():
        return ok(b.get(BASE))["items"][0].get("place_photo_id")

    assert photo() is None
    with SessionLocal.begin() as db:
        db.add(Place(id="district", name="街区", kind="district"))
        db.flush()
        for key, visibility, display in [
            ("cover", "public", "site"),
            ("private", "private", "site"),
            ("coarse", "public", "district"),
        ]:
            db.add(
                Record(
                    id=key,
                    author_id=author,
                    location_id="site",
                    display_location_id=display,
                    visibility=visibility,
                    media_ids=[key],
                )
            )
            db.add(
                MediaAsset(
                    id=key,
                    owner_id=author,
                    storage_key=key,
                    width=80,
                    height=80,
                    kind="record",
                    target_id=key,
                )
            )
    assert photo() == "cover"
    nearby = ok(write(b, "/search", data={"lat": 30.5, "lon": 114.3}))
    assert nearby["items"][0]["place_photo_id"] == "cover"
    with SessionLocal.begin() as db:
        db.get(Record, "cover").expires_at = now() + timedelta(minutes=30)
    assert photo() is None
    with SessionLocal.begin() as db:
        record = db.get(Record, "cover")
        record.expires_at = None
        record.visibility = "private"
    assert photo() is None
    with SessionLocal.begin() as db:
        db.get(Record, "cover").visibility = "public"
        db.add(Block(blocker_id=author, blocked_id=viewer))
    assert photo() is None
    assert ok(a.get(BASE))["items"][0]["place_photo_id"] == "cover"


def test_wuhan_visit_samples_cover_six_districts_without_duplicates(
    monkeypatch, client
):
    from app.modules.visits.models import Entry, Task
    from app.modules.visits.samples import seed
    from app.samples import populate

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    monkeypatch.setenv("TRACE_VISITS_MODE", "demo")
    with SessionLocal.begin() as db:
        populate(db)
        seed(db)
        db.flush()
        places = list(
            db.scalars(
                select(Place)
                .join(Task, Task.place_id == Place.id)
                .where(Task.status == "open")
            )
        )
        assert len(places) == len({(p.lat, p.lon) for p in places}) == 23
        assert all(
            p.lat is not None and p.lon is not None and p.parent_id for p in places
        )
        assert len({p.parent_id for p in places}) == 6
        assert sorted(db.scalars(select(Task.status).where(Task.status != "open"))) == [
            "accepted",
            "accepted",
            "claimed",
            "disputed",
            "submitted",
        ]
        letter = db.get(Task, "visit-preview-thanks")
        assert letter.amount == 0 and letter.thanks_body and letter.thanked_at
        assert letter.helper_id == db.get(Task, "visit-preview-5").requester_id
        orders = set(db.scalars(select(Task.id)))
        entries = set(db.scalars(select(Entry.id)))
        observer = db.get(User, "observer-visit-preview-6")
        avatar_id = observer.avatar_id
        assert avatar_id and observer.bio and not observer.display_name.startswith("武汉体验员")
    items = ok(client.get(BASE, params={"limit": 40}))["items"]
    assert len({item["place_photo_id"] for item in items}) == 23
    from app.modules.visits import preview

    location = dict(
        id="test-id", name="真实剧场", address="武汉市江岸区", lat=30.71, lon=114.11
    )
    monkeypatch.setattr(preview, "locations", {"observer-visit-preview-15": location})
    matched = ok(client.get(BASE, params={"q": "真实剧场"}))["items"]
    assert len(matched) == 1
    assert matched[0]["place"]["sample_poi"] == "test-id"
    assert not ok(client.get(BASE, params={"q": "江汉路小剧场"}))["items"]
    nearby = ok(
        client.post(BASE + "/search", json={"lat": 30.71, "lon": 114.11, "radius": 100})
    )
    assert nearby["items"][0]["distance_m"] == 0
    assert nearby["items"][0]["id"] == matched[0]["id"]
    assert ok(client.get(BASE + "/" + matched[0]["id"]))["place"] == matched[0]["place"]
    original = ok(client.get("/api/v1/places/" + matched[0]["place"]["id"]))
    assert original["name"] == "江汉路小剧场"
    with SessionLocal.begin() as db:
        seed(db)
        seed(db, refresh=True)
        db.flush()
        assert set(db.scalars(select(Task.id))) == orders
        assert set(db.scalars(select(Entry.id))) == entries
        assert db.get(User, "observer-visit-preview-6").avatar_id == avatar_id


def test_sample_refresh_preserves_previous_orders(setup, monkeypatch):
    from app.modules.visits.models import Task
    from app.modules.visits.samples import seed
    from app.modules.visits.worker import scan
    from app.samples import DEMO_ID

    monkeypatch.setenv("TRACE_SAMPLE", "1")
    with SessionLocal.begin() as db:
        db.add(
            User(
                id=DEMO_ID, handle="trace_demo", display_name="demo", password_hash="!"
            )
        )
        db.add(Place(name="小满汤面铺", kind="place"))
        db.flush()
        seed(db)
        seed(db)
        assert len(list(db.scalars(select(Task)))) == 1
    scan(now() + timedelta(hours=5))
    with SessionLocal.begin() as db:
        seed(db)
        seed(db)
        assert sorted(db.scalars(select(Task.status))) == ["expired", "open"]


def write(client, path, obj=None, data=None, key=None, method="POST"):
    headers = {"Idempotency-Key": key or str(uuid4())}
    if obj:
        headers["If-Match"] = str(obj["version"])
    return client.request(method, BASE + path, headers=headers, json=data or {})


def ok(r):
    assert r.is_success, r.text
    return r.json()


@pytest.fixture
def setup(make_user, monkeypatch):
    monkeypatch.setenv("TRACE_VISITS_MODE", "demo")
    users = [make_user(h) for h in ("traveller", "observer", "outside")]
    with SessionLocal.begin() as db:
        db.add(Place(id="site", kind="place", name="早餐店", lat=30.5, lon=114.3))
    t = now()
    data = {
        "place_id": "site",
        "title": "婴儿车如何进入早餐店？",
        "questions": [{"id": "q1", "prompt": "正门有无台阶？", "priority": True}],
        "starts_at": (t - timedelta(minutes=1)).isoformat(),
        "ends_at": (t + timedelta(hours=1)).isoformat(),
        "due_at": (t + timedelta(minutes=90)).isoformat(),
        "reward": {"unit": "demo_point", "amount": 8},
        "private_rule": "不走台阶",
    }
    return (*users, data)


def act(client, obj, action, body=None, **kw):
    return write(client, "/" + obj["id"] + "/" + action, obj, body, **kw)


def started(a, b, data):
    task = ok(write(a, "", data=data))
    task = ok(act(b, task, "claim", {"independent": True}))
    return ok(act(b, task, "check-in"))


def answer(t, images=None):
    return {
        "claim_id": t["claim_id"],
        "answers": [
            {
                "question_id": "q1",
                "source": "observed",
                "observed_at": now().isoformat(),
                "body": "正门有两级台阶，侧门通道被货物挡住了。",
                "media_ids": images or [],
            }
        ],
    }


def test_new_online_visit_requires_linked_poi(setup, monkeypatch):
    from app.modules import maps

    a, _, _, data = setup
    monkeypatch.setattr(maps, "online", lambda: True)
    assert write(a, "", data=data).status_code == 422
    with SessionLocal.begin() as db:
        site = db.get(Place, "site")
        site.provider, site.external_id = "amap", "B001"
    assert ok(write(a, "", data=data))["place"]["id"] == "site"


def test_private_delivery_and_settlement(setup):
    a, b, c, data = setup
    t = started(a, b, data)
    assert "不走台阶" not in str(t)
    assert c.get(BASE + "/" + t["id"]).status_code == 404
    assert ok(a.get(BASE + "/wallet"))["available"] == 92
    report = answer(t)
    t = ok(act(b, t, "draft", report, method="PUT"))
    assert "货物" not in a.get(BASE + "/" + t["id"]).text
    t = ok(act(b, t, "reports", report))
    assert "货物" in a.get(BASE + "/" + t["id"]).text
    assert act(c, t, "review", {"action": "accept"}).status_code in (403, 404)
    for i in range(2):
        assert (
            ok(act(a, t, "review", {"action": "accept"}, key="accept"))["status"]
            == "accepted"
        )
    assert ok(b.get(BASE + "/wallet"))["available"] == 108
    assert ok(a.get(BASE + "/wallet"))["reserved"] == 0


def test_private_thanks_only_after_acceptance_and_revocable(setup):
    a, b, c, data = setup
    t = started(a, b, data)
    t = ok(act(b, t, "reports", answer(t)))
    note = {"body": "多亏你，我换了个入口。"}
    assert act(a, t, "thanks", note).status_code == 409
    t = ok(act(a, t, "review", {"action": "accept"}))
    assert "thanks" in t["allowed_actions"]
    assert act(a, t, "thanks", {"body": "  "}).status_code == 422
    assert act(b, t, "thanks", note).status_code == 403
    assert act(c, t, "thanks", note).status_code == 404
    sent = ok(act(a, t, "thanks", note, key="same"))
    retry = ok(act(a, t, "thanks", note, key="same"))
    assert sent["version"] == retry["version"]
    assert "withdraw-thanks" in sent["allowed_actions"]
    assert act(a, sent, "thanks", note).status_code == 409
    assert act(b, sent, "withdraw-thanks").status_code == 403
    path = BASE + "/" + sent["id"]
    assert c.get(path).status_code == 404
    received = ok(b.get(path))
    assert received["thanks_body"] == note["body"] and "private_rule" not in received
    assert "withdraw-thanks" not in received["allowed_actions"]
    personal = ok(b.get(BASE + "?scope=taken"))["items"][0]
    assert personal["thanked_at"] and "thanks_body" not in personal
    notices_url = "/api/v1/notifications?kind=visit"
    notices = ok(b.get(notices_url))["items"]
    assert len([x for x in notices if "回信" in x["text"]]) == 1
    assert note["body"] not in str(notices)
    updated = ok(act(a, sent, "decision", {"choice": "change"}, method="PUT"))
    assert "decision" not in ok(b.get(path))
    assert act(a, sent, "withdraw-thanks").status_code == 412
    removed = ok(act(a, updated, "withdraw-thanks"))
    assert note["body"] not in str(removed) and "thanks" not in removed["allowed_actions"]
    assert "thanks_body" not in ok(b.get(path))
    assert "回信" not in str(ok(b.get(notices_url))["items"])
    assert act(a, removed, "thanks", note).status_code == 409
    assert "thanks_body" not in ok(act(a, t, "thanks", note, key="same"))
    assert ok(b.get(BASE + "/wallet"))["available"] == 108


def test_one_thanks_for_concurrent_submissions_and_block_hides_note(setup):
    from app.core import Block

    a, b, _, data = setup
    data["reward"]["amount"] = 0
    t = started(a, b, data)
    t = ok(act(b, t, "reports", answer(t)))
    t = ok(act(a, t, "review", {"action": "accept"}))
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda msg: act(a, t, "thanks", {"body": msg}), ["谢谢你！", "少绕路了！"]))
    assert sorted(r.status_code for r in results) == [200, 412]
    with SessionLocal.begin() as db:
        db.add(Block(blocker_id=ok(b.get("/api/v1/me"))["id"], blocked_id=ok(a.get("/api/v1/me"))["id"]))
    for person in (a, b):
        hidden = ok(person.get(BASE + "/" + t["id"]))
        assert hidden["restricted"] and "thanks_body" not in hidden and "thanked_at" not in hidden


def test_race_and_idempotency(setup):
    a, b, c, data = setup
    t = ok(write(a, "", data=data, key="one"))
    assert ok(write(a, "", data=data, key="one"))["id"] == t["id"]
    assert (
        write(a, "", data={**data, "title": "其他需求"}, key="one").status_code == 409
    )
    assert act(a, t, "claim", {"independent": True}).status_code == 403
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda u: act(u, t, "claim", {"independent": True}), [b, c])
        )
    assert sum(x.is_success for x in results) == 1
    assert act(a, t, "cancel").status_code == 412
    helper = [b, c][int(results[1].is_success)]
    reopened = ok(act(helper, ok(next(x for x in results if x.is_success)), "release"))
    assert reopened["status"] == "open"
    assert act(helper, reopened, "claim", {"independent": True}).status_code == 409
    assert ok(act(a, reopened, "cancel"))["status"] == "cancelled"
    assert ok(a.get(BASE + "/wallet"))["available"] == 100


def test_photo_privacy_revision_and_block(setup):
    from io import BytesIO

    from app.core import Block
    from app.modules.visits.worker import scan
    from PIL import Image

    a, b, c, data = setup
    data["questions"][0].update(
        evidence="photo_or_detail", alternative="说明禁拍告示细节"
    )
    t = started(a, b, data)
    buf = BytesIO()
    Image.new("RGB", (120, 160), "red").save(buf, format="PNG")
    pic = ok(
        b.post("/api/v1/media", files={"file": ("p.png", buf.getvalue(), "image/png")})
    )["id"]
    path = "/api/v1/media/" + pic
    t = ok(act(b, t, "draft", answer(t, [pic]), method="PUT"))
    assert a.get(path).status_code == 404
    assert b.get(path).status_code == 200
    t = ok(act(b, t, "reports", answer(t, [pic])))
    assert a.get(path).status_code == 200
    assert c.get(path + "?variant=thumb").status_code == 404
    t = ok(
        act(
            a,
            t,
            "review",
            {
                "action": "request_revision",
                "reason": "说明入口方向",
                "question_ids": ["q1"],
            },
        )
    )
    second = answer(t)
    second["answers"][0]["body"] = "补充：入口位于北侧，现场图见首版。"
    t = ok(act(b, t, "reports", second))
    assert len(t["reports"]) == 2 and a.get(path).is_success
    with SessionLocal.begin() as db:
        db.add(
            Block(
                blocker_id=ok(a.get("/api/v1/me"))["id"],
                blocked_id=ok(b.get("/api/v1/me"))["id"],
            )
        )
    assert a.get(path).status_code == 404
    scan()
    restricted = ok(a.get(BASE + "/" + t["id"]))
    assert restricted["restricted"] and "reports" not in restricted
    assert restricted["status"] == "disputed"
    scan(now() + timedelta(days=3))
    assert ok(a.get(BASE + "/wallet"))["reserved"] == 8


def test_deadlines_and_submission_evidence(setup, monkeypatch):
    from datetime import datetime

    from app.modules.visits import router
    from app.modules.visits.worker import scan

    a, b, c, data = setup
    t = started(a, b, data)
    bad = answer(t)
    bad["answers"][0].update(source="unknown")
    assert act(b, t, "reports", bad).status_code == 422
    bad["answers"][0].update(source="closed", body="东门入口公告写明今天闭店检修")
    t = ok(act(b, t, "reports", bad))
    deadline = datetime.fromisoformat(t["next_action_at"])
    scan(deadline - timedelta(seconds=1))
    assert ok(a.get(BASE + "/" + t["id"]))["status"] == "submitted"
    scan(deadline)
    scan(deadline)
    assert ok(b.get(BASE + "/wallet"))["available"] == 108
    assert (
        ok(
            act(
                a,
                ok(a.get(BASE + "/" + t["id"])),
                "decision",
                {"choice": "change", "outcome": "skipped"},
                method="PUT",
            )
        )["decision"]["choice"]
        == "change"
    )
    t = started(a, c, data)
    monkeypatch.setattr(router, "now", lambda: datetime.fromisoformat(data["due_at"]))
    assert act(c, t, "reports", answer(t)).status_code == 409
    assert ok(a.get(BASE + "/" + t["id"]))["status"] == "expired"


def test_private_place_filter_search_and_occupation(setup):
    a, b, c, data = setup
    with SessionLocal.begin() as db:
        db.add(Place(id="hidden", kind="place", scope="private", name="私密"))
    assert write(a, "", data={**data, "place_id": "hidden"}).status_code == 404
    t = ok(write(a, "", data=data))
    assert (
        len(ok(b.post(BASE + "/search", json={"lat": 30.5, "lon": 114.3}))["items"])
        == 1
    )
    assert not ok(b.post(BASE + "/search", json={"lat": 31.5, "lon": 114.3}))["items"]
    t2 = ok(write(c, "", data=data))

    def claim(obj):
        return act(b, obj, "claim", {"independent": True})

    with ThreadPoolExecutor(2) as pool:
        res = list(pool.map(claim, [t, t2]))
    assert sorted(r.status_code for r in res) == [200, 409]


def test_disallow_non_sample_and_invalid_qualification(setup, monkeypatch):
    a, b, c, data = setup
    t = ok(write(a, "", data=data))
    assert act(b, t, "claim", {"independent": False}).status_code == 422
    monkeypatch.setenv("TRACE_TESTING", "0")
    monkeypatch.setenv("TRACE_SAMPLE", "0")
    monkeypatch.setenv("TRACE_E2E", "0")
    assert write(a, "", data=data).status_code == 403
    assert not ok(c.get(BASE))["items"]
    monkeypatch.delenv("TRACE_VISITS_MODE")
    assert ok(write(a, "", data=data))["reward"]["status"] == "reserved"
    data["reward"]["amount"] = 0
    assert ok(write(c, "", data=data))["reward"]["status"] == "free"


def test_revision_dispute_admin(setup, make_user):
    a, b, c, data = setup
    admin = make_user("judge")
    with SessionLocal.begin() as db:
        db.scalar(select(User).filter_by(handle="judge")).role = "admin"
    t = started(a, b, data)
    assert (
        act(b, t, "reports", {"claim_id": t["claim_id"], "answers": []}).status_code
        == 422
    )
    t = ok(act(b, t, "reports", answer(t)))
    revision = {
        "action": "request_revision",
        "reason": "请说明侧门",
        "question_ids": ["q1"],
    }
    t = ok(act(a, t, "review", revision))
    t = ok(act(b, t, "reports", answer(t)))
    assert len(t["reports"]) == 2
    assert act(a, t, "review", revision).status_code == 409
    t = ok(act(a, t, "disputes", {"reason": "现场图片与门店不符"}))
    assert act(a, t, "review", {"action": "accept"}).status_code == 409
    url = "/api/v1/admin/visit-disputes"
    assert c.get(url).status_code == 403
    assert ok(admin.get(url))["items"][0]["id"] == t["id"]
    for operation in ("assign", "resolve"):
        t = ok(
            admin.post(
                url + "/" + t["id"] + "/" + operation,
                headers={"Idempotency-Key": operation, "If-Match": str(t["version"])},
                json={"reason": "与门店无关", "verdict": "reject"}
                if operation == "resolve"
                else {},
            )
        )
    assert t["status"] == "rejected"
    assert ok(a.get(BASE + "/wallet"))["available"] == 100


def test_demo_gate_and_deadline(setup, monkeypatch):
    a, _b, c, data = setup
    task = ok(write(a, "", data=data))
    monkeypatch.setenv("TRACE_VISITS_MODE", "off")
    assert write(c, "", data=data).status_code == 403
    from app.modules.visits.worker import scan

    scan(now() + timedelta(hours=2))
    scan(now() + timedelta(hours=2))
    assert ok(a.get(BASE + "/" + task["id"]))["status"] == "expired"
    assert ok(a.get(BASE + "/wallet"))["available"] == 100


def test_free_help_without_ledger(setup):
    a, b, _, data = setup
    data["reward"]["amount"] = -1
    assert write(a, "", data=data).status_code == 422
    data["reward"]["amount"] = 0
    t = started(a, b, data)
    assert t["reward"]["status"] == "free"
    t = ok(act(b, t, "reports", answer(t)))
    t = ok(act(a, t, "review", {"action": "accept"}))
    assert t["status"] == "accepted" and t["reward"]["status"] == "free"
    ok(act(a, ok(write(a, "", data=data)), "cancel"))
    for user in (a, b):
        assert ok(user.get(BASE + "/wallet")) == {"available": 100, "reserved": 0, "entries": []}
