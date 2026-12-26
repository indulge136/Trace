from io import BytesIO
from zipfile import ZipFile

from app.core import SessionLocal, User

API = "/api/v1"


def me(client):
    return client.get(API + "/me").json()


def begin(client, target, kind="friend"):
    return client.post(f"{API}/{kind}-requests", json={"target_user_id": target})


def accept(client, rid, kind="friend"):
    return client.put(f"{API}/{kind}-requests/{rid}/status", json={"status": "accepted"})


def test_login_password_export_and_removal(client, make_user):
    first = make_user("walker")
    uid = me(first)["id"]
    assert client.get(API + "/me", headers={"X-Demo-User": uid}).status_code == 401
    credentials = {"handle": "WALKER", "password": "Trace-Test1234"}
    assert client.post(API + "/auth/login", json=credentials).json()["id"] == uid
    assert len(client.get(API + "/me/sessions").json()["items"]) == 2
    assert first.put(
        API + "/me/password",
        json={"current_password": credentials["password"], "new_password": "second-test-pass"},
    ).is_success
    assert client.get(API + "/me").status_code == 401
    editable = {"display_name": "行者", "settings": {"discoverable": True}, "interests": ["观察鸟类"]}
    assert first.patch(API + "/me", json=editable, headers={"If-Match": "1"}).is_success
    assert first.patch(API + "/me", json=editable, headers={"If-Match": "1"}).status_code == 412
    public = client.get(API + "/users/" + uid).json()
    assert public["display_name"] == "行者" and "settings" not in public
    job = first.post(API + "/me/exports").json()
    assert client.get(job["download_url"]).status_code == 401
    assert "records.json" in ZipFile(BytesIO(first.get(job["download_url"]).content)).namelist()
    assert first.request("DELETE", API + "/me", json={"current_password": "second-test-pass"}).is_success
    assert first.get(API + "/me").status_code == 401
    assert client.get(API + "/users/" + uid).status_code == 404


def test_quick_record_settings_are_private_versioned_and_require_visible_sharing(make_user):
    owner, other = make_user("camera"), make_user("writer")
    uid = me(owner)["id"]
    photo = {
        "shown": ["photo"],
        "photo_limit": 1,
        "visibility": "private",
        "share_duration": None,
        "show_location": False,
        "review": False,
        "topics": [],
    }
    settings = {"settings": {"quick_record": photo}}
    headers = {"If-Match": str(me(owner)["version"])}
    assert owner.patch(API + "/me", json=settings, headers=headers).is_success
    assert owner.patch(API + "/me", json=settings, headers=headers).status_code == 412
    assert owner.patch(API + "/me", json={"settings": {"discoverable": True}}).is_success
    assert me(owner)["settings"]["quick_record"] == photo
    assert me(other)["settings"]["quick_record"] is None
    assert "settings" not in other.get(API + "/users/" + uid).json()
    for invalid in (
        {"shown": ["time", "shortcuts"]},
        {"shown": ["photo", "review"]},
        {"visibility": "public"},
        {"visibility": "selected"},
        {"topics": ["隐藏主题"]},
        {"review": True},
        {"photo_limit": 15},
    ):
        payload = {"settings": {"quick_record": {**photo, **invalid}}}
        assert owner.patch(API + "/me", json=payload).status_code == 422
    assert me(owner)["settings"]["quick_record"] == photo
    for shown in (["photo", "location"], ["photo", "audience"]):
        legacy = {**photo, "shown": shown, "show_location": True}
        with SessionLocal.begin() as db:
            db.get(User, uid).settings = {"quick_record": legacy}
        assert me(owner)["settings"]["quick_record"]["show_location"] is False
        assert owner.patch(API + "/me", json={"settings": {"quick_record": legacy}}).is_success
        assert me(owner)["settings"]["quick_record"]["show_location"] is False


def test_friend_pair_group_invite_and_revocation(make_user):
    a, b, c = [make_user(name) for name in ("one", "two", "three")]
    aid, bid = me(a)["id"], me(b)["id"]
    incoming = begin(a, bid).json()
    assert begin(b, aid).json()["id"] == incoming["id"]
    assert not a.get(API + "/friends").json()["items"]
    assert accept(c, incoming["id"]).status_code == 404
    assert accept(b, incoming["id"]).is_success
    group = a.post(API + "/groups", json={"name": "同伴", "member_ids": [bid, bid]}).json()
    assert group["member_ids"] == [bid]
    assert b.delete(API + "/groups/" + group["id"]).status_code == 404
    post = a.post(
        API + "/records", json={"body": "测试分享", "visibility": "selected", "recipient_ids": [bid]}
    ).json()
    url = API + "/records/" + post["id"]
    assert b.get(url).is_success
    assert a.delete(API + "/friends/" + bid).status_code == 204
    assert b.get(url).status_code == 404
    assert a.get(url).json()["visibility"] == "private"
    assert a.get(API + "/groups").json()["items"][0]["member_ids"] == []
    token = b.post(API + "/invites").json()["token"]
    invitation = a.post(API + "/invites/redeem", json={"token": token}).json()
    assert c.post(API + "/invites/redeem", json={"token": token}).status_code == 409
    assert accept(b, invitation["id"]).is_success
    assert b.get(url).status_code == 404


def test_request_chat_read_receipts_and_block(make_user):
    a, b, c = [make_user(name) for name in ("aaa", "bbb", "ccc")]
    aid, bid = me(a)["id"], me(b)["id"]
    request = begin(a, bid, "contact").json()
    assert me(b)["unread_count"] == 1
    assert not b.get(API + "/conversations").json()["items"]
    chat = accept(b, request["id"], "contact").json()["conversation_id"]
    assert not a.get(API + "/friends").json()["items"]
    url = f"{API}/conversations/{chat}"
    same = {"Idempotency-Key": "retry"}
    assert a.post(url + "/messages", json={"body": "一起去吗"}, headers=same).is_success
    assert a.post(url + "/messages", json={"body": "一起去吗"}, headers=same).is_success
    assert a.post(url + "/messages", json={"body": "不同内容"}, headers=same).status_code == 409
    assert len(b.get(url + "/messages").json()["items"]) == 1
    assert c.get(url + "/messages").status_code == 404
    assert b.put(url + "/read").json()["unread_count"] == 0
    assert b.put(API + "/blocks/" + aid).is_success
    assert a.post(url + "/messages", json={"body": "再来"}).status_code == 404
    assert begin(a, bid).status_code == 404
    assert b.delete(API + "/blocks/" + aid).is_success
    assert a.get(url + "/messages").json()["conversation"]["status"] == "ended"
    assert a.post(url + "/messages", json={"body": "再来"}).status_code == 409


def test_moderation_favorites_and_permissions(make_user):
    a, b, mod = [make_user(name) for name in ("alice", "bob", "admin")]
    admin_id = me(mod)["id"]
    with SessionLocal.begin() as db:
        db.get(User, admin_id).role = "admin"
    post = a.post(API + "/records", json={"body": "样本文本", "visibility": "public"}).json()
    rid = post["id"]
    assert b.put(API + "/favorites/record/" + rid).is_success
    report = b.post(
        API + "/reports", json={"kind": "record", "target_id": rid, "reason": "内容不合适"}
    ).json()
    assert b.get(API + "/admin/reports").status_code == 403
    decision = f"{API}/admin/reports/{report['id']}/decisions"
    assert mod.post(decision, json={"action": "hide", "reason": "核实"}).is_success
    assert b.get(API + "/favorites").json()["items"][0]["target"] is None
    assert mod.post(decision, json={"action": "restore", "reason": "复查"}).is_success
    assert b.get(API + "/favorites").json()["items"][0]["target"]["id"] == rid
    assert len(mod.get(API + "/admin/reports").json()["items"][0]["history"]) == 2


def test_private_history_and_hidden_profile_are_not_public(make_user, client):
    owner, viewer = make_user("city_owner"), make_user("new_visitor")
    uid = me(owner)["id"]
    viewer_id = me(viewer)["id"]
    private = owner.post(API + "/records", json={"body": "私人日记"}).json()
    owner.patch(
        API + "/me",
        json={
            "bio": "一张城市地图",
            "interests": ["不公开的爱好"],
            "settings": {"show_interests": False, "discoverable": False},
        },
    )
    public = viewer.get(API + "/users/" + uid).json()
    assert public["interests"] == [] and "settings" not in public and "password_hash" not in public
    assert viewer.get(API + "/users?q=city_owner").json()["items"] == []
    assert viewer.get(API + "/users?handle=city_owner").json()["items"][0]["id"] == uid
    assert client.get(API + "/records/" + private["id"]).status_code == 404
    assert viewer.put(API + "/favorites/record/" + private["id"]).status_code == 404
    assert (
        viewer.post(
            API + "/reports", json={"kind": "record", "target_id": private["id"], "reason": "测试"}
        ).status_code
        == 404
    )
    assert viewer.get(owner.post(API + "/me/exports").json()["download_url"]).status_code == 404
    assert viewer.patch(API + "/me", json={"settings": {"default_recipient_ids": [uid]}}).status_code == 409
    assert accept(owner, begin(viewer, uid).json()["id"]).is_success
    response = owner.patch(API + "/me", json={"settings": {"default_recipient_ids": [viewer_id]}})
    assert response.json()["settings"]["default_recipient_ids"] == [viewer_id]
    assert viewer.put(API + "/blocks/" + uid).is_success
    assert me(owner)["settings"]["default_recipient_ids"] == []
    assert viewer.get(API + "/users/" + uid).status_code == 404
    assert owner.get(API + "/users/" + viewer_id).status_code == 404
    assert viewer.get(API + "/users?handle=city_owner").json()["items"] == []


def test_account_removal_clears_pending_activity_and_authorizations(make_user):
    a, b, c = [make_user(name) for name in ("cloud", "tide", "river")]
    aid, bid, cid = [me(user)["id"] for user in (a, b, c)]
    assert accept(b, begin(a, bid).json()["id"]).is_success
    assert a.post(API + "/groups", json={"name": "亲友", "member_ids": [bid]}).is_success
    assert b.post(API + "/groups", json={"name": "同学", "member_ids": [aid]}).is_success
    personal = a.post(
        API + "/records", json={"body": "分享", "visibility": "selected", "recipient_ids": [bid]}
    ).json()
    public = a.post(API + "/records", json={"body": "公开", "visibility": "public"}).json()
    assert b.put(API + "/favorites/record/" + public["id"]).is_success
    assert begin(a, cid, "contact").is_success
    assert c.get(API + "/contact-requests").json()["items"]
    assert a.request("DELETE", API + "/me", json={"current_password": "Trace-Test1234"}).status_code == 204
    assert b.get(API + "/groups").json()["items"][0]["member_ids"] == []
    assert b.get(API + "/friends").json()["items"] == []
    assert b.get(API + "/records/" + personal["id"]).status_code == 404
    assert b.get(API + "/favorites").json()["items"][0]["target"] is None
    assert c.get(API + "/contact-requests").json()["items"] == []
    assert me(c)["unread_count"] == 0


def test_contact_decline_cooldown_and_private_chat_boundary(make_user):
    a, b, c = [make_user(name) for name in ("guest", "member", "third")]
    bid = me(b)["id"]
    assert b.patch(API + "/me", json={"settings": {"allow_stranger_contact": False}}).is_success
    assert begin(a, bid, "contact").status_code == 403
    assert b.patch(API + "/me", json={"settings": {"allow_stranger_contact": True}}).is_success
    req = begin(a, bid, "contact").json()
    url = API + "/contact-requests/" + req["id"] + "/status"
    assert b.put(url, json={"status": "declined"}).is_success
    assert begin(a, bid, "contact").status_code == 409
    assert not a.get(API + "/conversations").json()["items"]
    chat = accept(b, begin(c, bid, "contact").json()["id"], "contact").json()["conversation_id"]
    sent = b.post(API + "/conversations/" + chat + "/messages", json={"body": "聊聊"}).json()
    data = {"kind": "message", "target_id": sent["id"], "reason": "举报一条消息"}
    assert a.post(API + "/reports", json=data).status_code == 404
    assert c.post(API + "/reports", json=data).is_success
    assert c.put(API + "/conversations/" + chat + "/status", json={"status": "ended"}).is_success
    assert b.post(API + "/conversations/" + chat + "/messages", json={"body": "消息"}).status_code == 409
