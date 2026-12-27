"""Opt-in example content. Profiles and experiences are fictional, including those at real campus landmarks."""

import json
import os
import re
import secrets
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from random import Random
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import Favorite, Friendship, MediaAsset, Place, Record, User, WriteReceipt, blocked_ids, now, uid, utc
from app.media import bind_media, path_for, save_image
from app.modules.mates import MatePost, MateReply, Topic, resolve_topics
from app.modules.places import Answer, Question
from app.modules.record_engagement import RecordComment, RecordLike
from app.modules.records import Recipient
from app.modules.social.accounts import password_hash
from app.modules.social.models import ContactRequest, Conversation, Group, GroupMember, MealPlan, Message
from app.modules.social.relationships import friend_list, pair_key
from app.sample_community import (
    CHATS, GROUPS, INQUIRIES, INVITATIONS, JOURNALS, MEALS, NEARBY_ENTRIES, PROFILES, SHARED_TRAILS, TRAILS,
    Entry, NearbyEntry, Profile,
)
from app.sample_sites import SITES

MEDIA = Path(__file__).parent / "sample_media"
DEMO_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#sample-account"))
DEMO_HANDLE = "trace_demo"
TRAIL_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#sample-trails"))
SHARED_TRAIL_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#shared-trails"))
NEARBY_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#nearby-notes"))
LIFE_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#life-memories"))
MOMENTS_ID = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#campus-moments"))
CAMPUS_ID = "333081a9-5e4e-5df6-9dc0-1e7ff641b4a3"
CAMPUS_FILE = Path(__file__).with_name("campus.local.json")
if not CAMPUS_FILE.is_file():
    CAMPUS_FILE = Path(__file__).with_name("campus.json")


def demo_available(db: Session) -> bool:
    if os.getenv("TRACE_SAMPLE") != "1":
        return False
    user = db.get(User, DEMO_ID)
    return bool(
        user
        and re.fullmatch(rf"{DEMO_HANDLE}(?:_[0-9]+)?", user.handle)
        and user.status == "active"
        and user.role == "user"
    )


# The original nine examples also identify installations eligible for the one-time expansion.
SPOTS = [
    (
        "cafe",
        "江岸区",
        "青苔花房咖啡",
        "黎黄陂路 · 临街小院",
        30.5902,
        114.2958,
        "穿过一排绿植才看到吧台。靠窗那张长桌下午有光，拿铁可以换燕麦奶，我在这儿写完了两张明信片。",
        ["咖啡", "窗边座位", "安静"],
        28,
        5,
    ),
    (
        "noodles",
        "武昌区",
        "小满汤面铺",
        "粮道街 · 街角小店",
        30.5480,
        114.3020,
        "今天试了鲜虾汤面，汤底很清，溏心蛋刚刚好。十二点前来的，靠墙还有一排单人位。",
        ["午餐", "一个人吃饭", "面食"],
        26,
        8,
    ),
    (
        "book",
        "江汉区",
        "纸间旧书店",
        "西北湖 · 湖边巷口",
        30.6081,
        114.2653,
        "二楼整面墙都是旧书，翻到一本夹着车票的诗集。店里的椅子可以坐，包放在楼梯旁的柜子里。",
        ["独立书店", "读书", "安静"],
        None,
        0,
    ),
    (
        "pizza",
        "武昌区",
        "小院薄底披萨",
        "楚河汉街 · 水岸街巷",
        30.5527,
        114.3371,
        "两个人刚好分一张披萨。边缘烤得焦脆，喜欢番茄味的可以多要一小碟酱。",
        ["披萨", "晚餐", "两人餐"],
        48,
        12,
    ),
    (
        "cat",
        "汉阳区",
        "猫爪拐角",
        "显正街 · 小巷转角",
        30.5515,
        114.2733,
        "在巷口等朋友，窗边这只奶牛猫也一起等了十分钟。隔着玻璃拍了张正脸。",
        ["街拍", "猫", "散步"],
        None,
        None,
    ),
    (
        "bread",
        "江岸区",
        "麦子慢烘焙",
        "解放大道 · 二七路口",
        30.6209,
        114.3108,
        "早上九点赶上刚出炉的杂粮包。问了店员，可以帮忙切片，带回去冻起来当一周早餐。",
        ["烘焙", "早餐"],
        19,
        0,
    ),
    (
        "bike",
        "汉阳区",
        "月湖骑行驿站",
        "月湖 · 湖畔绿道",
        30.5625,
        114.2503,
        "在这里给车打足了气。绕湖这一圈树荫很多，沿途有两处饮水点，慢慢骑了四十分钟。",
        ["骑行", "户外", "新手友好"],
        0,
        None,
    ),
    (
        "game",
        "洪山区",
        "六点半桌游室",
        "街道口 · 珞喻路旁",
        30.5262,
        114.3482,
        "朋友第一次玩，店员带着试了一轮才开始计时。四个人开了两局，靠里的桌子更安静。",
        ["桌游", "新手友好", "轻策略"],
        35,
        0,
    ),
    (
        "river",
        "武昌区",
        "取景框摄影空间",
        "徐家棚 · 江边展厅",
        30.5879,
        114.3355,
        "周末逛了公路旅行摄影展，最喜欢这张红色山谷。展厅不大，仔细看完大概半小时。",
        ["看展", "摄影", "旅行"],
        0,
        0,
    ),
]


def _seed_original(db: Session) -> None:
    instant = now()
    people = []
    for handle, name in [
        ("mian", "小绵"),
        ("yuan", "阿远"),
        ("cheng", "橙子"),
        ("zhou", "小舟"),
        ("song", "松松"),
        ("mo", "莫北"),
    ]:
        people.append(
            User(
                handle="example_" + handle,
                display_name=name,
                password_hash="!",
                bio="武汉生活 · 示例用户",
                settings={"allow_stranger_contact": False},
            )
        )
    city = Place(kind="city", name="武汉", aliases=["武汉市", "Wuhan"])
    db.add_all([city, *people])
    db.flush()
    districts = {d: Place(kind="area", name=d, parent_id=city.id) for d in sorted({s[1] for s in SPOTS})}
    db.add_all(districts.values())
    db.flush()

    venues = {}
    footprints = {}
    for index, (key, district, name, address, lat, lon, body, tags, price, wait) in enumerate(SPOTS):
        author = people[index % len(people)]
        venue = Place(
            kind="place",
            name=name,
            parent_id=districts[district].id,
            description=address + "（示例地点）",
            lat=lat,
            lon=lon,
        )
        db.add(venue)
        db.flush()
        venues[key] = venue
        asset = save_image(db, author.id, (MEDIA / (key + ".jpg")).read_bytes())
        occurred = instant - timedelta(hours=2 + 9 * index)
        record = Record(
            author_id=author.id,
            body=body,
            kind="note" if key == "cat" else "review",
            location_id=venue.id,
            display_location_id=venue.id,
            visibility="public",
            media_ids=[asset.id],
            occurred_at=occurred,
            created_at=occurred,
            topics=resolve_topics(db, tags),
            experience={
                "currency": "CNY",
                "cost_minor": None if price is None else price * 100,
                "wait_min": wait,
            },
        )
        db.add(record)
        db.flush()
        bind_media(db, author, [asset.id], "record", record.id)
        footprints[key] = record

    for index, (key, body) in enumerate(
        [
            ("cafe", "想带电脑坐一会儿，窗边有可以用的插座吗？"),
            ("game", "周末一个人来，有适合第一次玩的拼桌吗？"),
            ("book", "店里的旧书可以带自己的书来交换吗？"),
        ]
    ):
        created = instant - timedelta(hours=5 + index)
        question = Question(
            asker_id=people[index + 2].id,
            node_id=venues[key].id,
            body=body,
            topics=footprints[key].topics[:1],
            created_at=created,
        )
        db.add(question)
        db.flush()
        if key == "cafe":
            for offset, (source, reply) in enumerate(
                [
                    ("亲自体验", "窗边长桌的两头有插座，我坐在靠绿植那边，充电线带一米长就够了。"),
                    ("询问现场人员", "下午去问过，长桌满了也可以坐靠墙的双人桌，桌下有插座。"),
                ]
            ):
                observed = created + timedelta(hours=offset + 1)
                db.add(
                    Answer(
                        author_id=people[offset].id,
                        question_id=question.id,
                        body=reply,
                        created_at=observed,
                        updated_at=observed,
                        source=source,
                        observed_date=observed.astimezone(ZoneInfo("Asia/Shanghai")).date(),
                        helpful_at=observed + timedelta(minutes=5) if not offset else None,
                    )
                )

    plans = [
        (
            "bike",
            "offline",
            "周六沿月湖慢骑一圈",
            "八点从驿站出发，沿途想拍照就停一停。骑完可以一起过早。",
            ["骑行", "摄影"],
            [6],
            480,
            90,
        ),
        (
            "game",
            "offline",
            "周日下午拼一桌轻策略",
            "还有两个空位。想先试一局再选游戏，第一次玩也欢迎来。",
            ["桌游", "轻策略"],
            [7],
            840,
            180,
        ),
        (
            None,
            "online",
            "找晚上一起玩合作游戏的朋友",
            "周三和周五晚上能玩一会儿，想慢慢建个家，不赶进度。",
            ["饥荒联机版", "合作游戏"],
            [3, 5],
            1200,
            120,
        ),
        (
            "noodles",
            "offline",
            "粮道街的工作日午餐",
            "在街口上班，午休一小时。面馆和附近的小炒都可以，想换着尝一尝。",
            ["午餐", "饭搭子"],
            [1, 2, 3, 4, 5],
            720,
            60,
        ),
        (
            None,
            "either",
            "交换最近读到的一本书",
            "想试试两个人轮流荐书，不限书目。可以线上聊，也可以找间咖啡馆。",
            ["读书", "交流"],
            [],
            0,
            0,
        ),
    ]
    for index, (key, mode, title, body, tags, days, start, duration) in enumerate(plans):
        windows = [
            dict(
                kind="weekly",
                iso_weekday=day,
                start_minute=start,
                duration_min=duration,
                timezone="Asia/Shanghai",
            )
            for day in days
        ]
        post = MatePost(
            author_id=people[index].id,
            meal_type="午餐" if "饭搭子" in tags else None,
            title=title,
            body=body,
            mode=mode,
            node_id=venues[key].id if key else None,
            windows=windows,
            source_record_id=footprints[key].id if key else None,
            topics=resolve_topics(db, tags),
            created_at=instant - timedelta(hours=3 + 5 * index),
        )
        db.add(post)
        db.flush()
        if key == "bike":
            db.add(MateReply(post_id=post.id, author_id=people[5].id, body="我住得近，可以带打气筒。"))
    db.flush()


# All new photos are pre-encoded 600px square WebPs. Give every use its own attachment,
# so changing a post's audience or deleting an avatar never affects another post.
def _photo(db: Session, number: int, owner_id: str, kind: str, target_id: str) -> str:
    asset = MediaAsset(
        id=uid(), storage_key=uid(), owner_id=owner_id, kind=kind,
        target_id=target_id, width=600, height=600,
    )
    data = (MEDIA / f"photo-{number:03}.webp").read_bytes()
    path_for(asset).parent.mkdir(parents=True, exist_ok=True)
    path_for(asset).write_bytes(data)
    path_for(asset, True).write_bytes(data)
    db.add(asset)
    return asset.id


def _accounts(db: Session, original: dict[str, User], profiles=PROFILES) -> dict[str, User]:
    taken = set(db.scalars(select(User.handle)))
    people = {}
    for profile in profiles:
        handle = profile.handle
        user = original.get(handle)
        if user is None:
            # Never attach demo sessions or records to a visitor's chosen handle.
            suffix = 1
            while handle in taken:
                suffix += 1
                handle = f"{profile.handle}_{suffix}"
            taken.add(handle)
            user = User(id=DEMO_ID if profile.handle == DEMO_HANDLE else uid(), handle=handle)
            db.add(user)
        people[profile.handle] = user
        user.display_name = profile.name
        user.password_hash = password_hash(secrets.token_urlsafe(28))
        user.bio = profile.bio
        user.interests = list(profile.interests)
        user.settings = {**(user.settings or {}), "discoverable": True, "show_interests": True}
    db.flush()
    for profile in profiles:
        user = people[profile.handle]
        user.avatar_id = _photo(db, profile.avatar, user.id, "avatar", user.id)
    return people


def _map(db: Session, places: dict[str, Place]) -> None:
    district = db.get(Place, next(iter(places.values())).parent_id)
    districts = {
        p.name: p for p in db.scalars(select(Place).filter_by(
            parent_id=district.parent_id, kind="area", status="active", scope="public",
        ))
    }
    for name in sorted({site.district for site in SITES} - districts.keys()):
        area = Place(kind="area", name=name, parent_id=district.parent_id)
        districts[name] = area
        db.add(area)
    db.flush()
    for site in SITES:
        place = Place(
            name=site.name, kind="place", parent_id=districts[site.district].id,
            lat=site.lat, lon=site.lon, description=f"武汉市 · {site.district}（示例地点）",
        )
        db.add(place)
        places[site.name] = place
    db.flush()


# Distinct busy points are spread across the map. The feed still ranks by live interactions.
FEATURED = {
    "兰陵路邮电巷": 32,
    "巷里赣味馆": 30,
    "东湖听涛长廊": 29,
    "黎黄陂路小院": 27,
    "光谷万象天地": 26,
    "万松园烧肉屋": 25,
    "锅边边小馆": 24,
    "月湖东岸": 23,
    "中南路写字楼": 22,
    "纸间旧书店": 21,
    "青苔花房咖啡": 20,
    "街道口地下舞台": 19,
    "六点半桌游室": 18,
    "欧记大排档": 17,
}

ORIGINAL_COMMENTS = {
    "cafe": "燕麦拿铁加一点肉桂也很香。",
    "noodles": "虾是剥好的吗？",
    "book": "上次也找到一张车票，是九十年代的。",
    "pizza": "两个人可以拼两种口味吗？",
    "cat": "一人一猫，两位都很守时。",
    "bread": "我一般先切片再分装，第二天烤一下就好。",
    "bike": "驿站那边还有修车工具，记得用完放回去。",
    "game": "店员讲规则真的很有耐心。",
    "river": "照片拍出了油画的感觉。",
}


def _public_posts(db, people, places, topics, original, instant, rng):
    authors = list(people.values())
    feedback = []
    featured_authors = {post.author_id for name, post in original.items() if name in FEATURED}
    for key, _, name, *_ in SPOTS:
        feedback.append((original[name], (ORIGINAL_COMMENTS[key],), FEATURED.get(name)))
    for index, site in enumerate(SITES):
        place = places[site.name]
        likes = FEATURED.get(site.name)
        second = authors[index % len(authors)]
        eligible = [user for user in authors if user != second and not (likes and user.id in featured_authors)]
        interested = [user for user in eligible if site.topic in user.interests]
        first = rng.choice(interested or eligible)
        if likes:
            featured_authors.add(first.id)
        minutes = (33 - likes) * 23 if likes else rng.randint(60, 60 * 24 * 12)
        occurred = instant - timedelta(minutes=minutes)
        for author, body, photo, cost in [
            (first, site.body, site.photo, site.cost),
            (second, site.followup, site.second_photo, None),
        ]:
            experience = {}
            if cost is not None:
                experience = {"currency": "CNY", "cost_minor": cost * 100, "wait_min": rng.randint(0, 20)}
            record = Record(
                id=uid(), author_id=author.id, body=body, kind="review" if experience else "note",
                location_id=place.id, display_location_id=place.id, visibility="public",
                topics=[topics[site.topic]], experience=experience, occurred_at=occurred, created_at=occurred,
            )
            if photo:
                record.media_ids = [_photo(db, photo, author.id, "record", record.id)]
            db.add(record)
            if author == first:
                feedback.append((record, site.comments, likes))
            else:
                feedback.append((record, (), None))
            occurred -= timedelta(hours=rng.randint(3, 96))
    db.flush()

    for post, comments, likes in feedback:
        audience = [u for u in authors if u.id != post.author_id and u.id != DEMO_ID]
        rng.shuffle(audience)
        count = likes or rng.randint(2, 15 if post.media_ids else 7)
        created = utc(post.created_at)
        reacted = created + (instant - created) / 2
        for user in audience[:count]:
            db.add(RecordLike(user_id=user.id, record_id=post.id, created_at=reacted))
        for user in audience[:count // 2]:
            db.add(Favorite(user_id=user.id, kind="record", target_id=post.id, created_at=reacted))
        for rank, comment in enumerate(comments):
            db.add(RecordComment(
                author_id=audience[rank].id, record_id=post.id, body=comment,
                created_at=created + (instant - created) * ((rank + 1) / (len(comments) + 1)),
            ))


def journal_schedule(instant):
    """Keep the entire route together on the most recent day with all its stops in the past."""
    local = instant.astimezone(ZoneInfo("Asia/Shanghai"))
    route_day = local.date()
    if local.strftime("%H:%M") < max(entries[-1].at for entries in JOURNALS.values()):
        route_day -= timedelta(days=1)
    for handle, entries in JOURNALS.items():
        for index, entry in enumerate(entries):
            day = route_day - timedelta(days=1) if index == 0 else route_day
            occurred = datetime.combine(day, time.fromisoformat(entry.at), local.tzinfo)
            yield handle, index, entry, occurred.astimezone(UTC)


def _journal_entry(db, author, place, entry, occurred, recipients, record_id=None, reaction="seen"):
    record = Record(
        id=record_id or uid(), author_id=author.id, body=entry.text, location_id=place.id,
        display_location_id=place.id, visibility="selected" if recipients else "private",
        occurred_at=occurred, created_at=occurred,
    )
    if entry.image:
        record.media_ids = [_photo(db, entry.image, author.id, "record", record.id)]
    db.add(record)
    db.flush()
    for user in recipients:
        db.add(Recipient(
            record_id=record.id, user_id=user.id, reaction=None if user.id == DEMO_ID else reaction,
            created_at=occurred,
        ))
    return record


def _friends(db, people, places, instant):
    demo = people[DEMO_HANDLE]
    for name, handles in GROUPS.items():
        group = Group(owner_id=demo.id, name=name)
        db.add(group)
        db.flush()
        for handle in handles:
            friend = people[handle]
            low, high = sorted((demo.id, friend.id))
            db.add(Friendship(user_low=low, user_high=high))
            db.add(GroupMember(group_id=group.id, user_id=friend.id))
    db.flush()

    for handle, index, entry, occurred in journal_schedule(instant):
        author = people[handle]
        place = places[entry.place]
        recipients = [demo] if author != demo else [people[key] for key in GROUPS.get(entry.audience, ())]
        record = _journal_entry(db, author, place, entry, occurred, recipients)
        if entry.comment:
            when = occurred + (instant - occurred) / 3
            db.add(RecordLike(record_id=record.id, user_id=recipients[0].id, created_at=when))
            db.add(RecordComment(
                record_id=record.id, author_id=recipients[0].id, visibility="selected",
                body=entry.comment, created_at=when,
            ))
        if author != demo and index == 0:
            db.add(Favorite(user_id=demo.id, kind="record", target_id=record.id, created_at=occurred))

    for index, (handle, texts) in enumerate(CHATS.items()):
        friend = people[handle]
        low, high = sorted((demo.id, friend.id))
        start = instant - timedelta(hours=index + 1)
        chat = Conversation(user_low=low, user_high=high, pair_key=pair_key(low, high), created_at=start)
        db.add(chat)
        db.flush()
        for offset, body in enumerate(texts):
            sender = demo if offset == 1 else friend
            sent = start + timedelta(minutes=5 * offset)
            db.add(Message(
                conversation_id=chat.id, sender_id=sender.id, body=body,
                created_at=sent, read_at=sent + timedelta(minutes=1),
            ))


def trail_schedule(instant):
    local = instant.astimezone(ZoneInfo("Asia/Shanghai"))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    # Before lunch a short walk fits the time available, even for an overnight demo.
    early = local.strftime("%H:%M") < TRAILS[0][2].at
    if early:
        walk = [
            ("三阳路口袋花园", "换条小路，绕个圈走走。"),
            ("黎黄陂路小院", "好安静，能听见鞋底蹭过石板的声音。"),
            ("兰陵路邮电巷", "巷子里有个小家伙一路跟着我。"),
            ("沿江大道轮渡口", "走到江边，风一吹人就清醒了。"),
        ]
        start = max(midnight, local - timedelta(minutes=65))
        for i, (name, body) in enumerate(walk):
            occurred = start + (local - start) * i / (len(walk) - 1)
            yield occurred.astimezone(UTC), name, body, None
    for days, entries in TRAILS.items():
        if days == 0 and early:
            continue
        day = local.date() - timedelta(days=days)
        for entry in entries:
            occurred = datetime.combine(day, time.fromisoformat(entry.at), local.tzinfo)
            if occurred <= local:
                yield occurred.astimezone(UTC), entry.place, entry.text, entry.image


def _trail_places(db: Session) -> dict[str, Place]:
    return {
        place.name: place for place in db.scalars(
            select(Place).filter_by(kind="place", status="active", scope="public").where(
                Place.description.endswith("（示例地点）"), Place.lat.is_not(None), Place.lon.is_not(None),
            )
        )
    }


def _nearby_topics(db: Session, entries) -> dict:
    return {
        topic.name: {"name": topic.name, "id": topic.id}
        for topic in db.scalars(select(Topic).where(
            Topic.name.in_({entry.topic for entry in entries}), Topic.status == "active",
        ))
    }


def _nearby_post(
    db: Session, entry: NearbyEntry, place: Place, author_id: str, instant: datetime,
    topics: dict, record_id: str | None = None,
) -> Record:
    occurred = instant - timedelta(minutes=entry.minutes_ago)
    record = Record(
        id=record_id or uid(), author_id=author_id, body=entry.text, visibility="public",
        location_id=place.id, display_location_id=place.id, occurred_at=occurred, created_at=occurred,
        topics=[topics[entry.topic]] if entry.topic in topics else [],
    )
    if entry.image:
        record.media_ids = [_photo(db, entry.image, author_id, "record", record.id)]
    db.add(record)
    return record


def _seed_nearby(db: Session, instant: datetime) -> None:
    if not demo_available(db) or db.get(Record, NEARBY_ID):
        return
    places = _trail_places(db)
    anchor = places.get("兰陵路邮电巷")
    if not anchor or not anchor.parent_id:
        return

    # On older installations only the original six authors have fixed handles.
    # Match their authored examples too, so a visitor's handle alone is never sufficient.
    authors = dict(db.execute(
        select(User.handle, User.id).join(Record, Record.author_id == User.id).where(
            User.handle.in_({entry.author for entry in NEARBY_ENTRIES}),
            User.role == "user", User.status == "active",
            Record.status == "active", Record.visibility == "public",
            Record.body.in_([body for _, _, _, _, _, _, body, *_ in SPOTS]),
        )
    ).all())
    topics = _nearby_topics(db, NEARBY_ENTRIES)
    marker = NEARBY_ID
    for entry in NEARBY_ENTRIES:
        author_id = authors.get(entry.author)
        if not author_id or entry.place in places:
            continue
        place = Place(
            kind="place", name=entry.place, parent_id=anchor.parent_id, lat=entry.lat, lon=entry.lon,
            description="武汉市 · 江岸区（示例地点）",
        )
        db.add(place)
        db.flush()
        _nearby_post(db, entry, place, author_id, instant, topics, marker)
        marker = None
    db.flush()


def campus_center(db: Session) -> dict | None:
    campus = json.loads(CAMPUS_FILE.read_text(encoding="utf-8"))
    place = db.scalar(select(Place).filter_by(
        parent_id=CAMPUS_ID, kind="place", scope="public", status="active", name=campus["center"],
    ))
    if not place or place.lat is None or place.lon is None:
        return None
    return {"label": campus["label"], "name": place.name, "lat": place.lat, "lon": place.lon}


def _seed_campus(db: Session, instant: datetime) -> None:
    # The area itself marks this migration. Never recreate students or overwrite edited posts.
    if not demo_available(db) or db.get(Place, CAMPUS_ID):
        return
    campus = json.loads(CAMPUS_FILE.read_text(encoding="utf-8"))
    district = campus["district"]
    wuhan = select(Place.id).filter_by(kind="city", name="武汉", status="active", scope="public")
    district_id = db.scalar(select(Place.id).filter_by(
        kind="area", name=district, status="active", scope="public",
    ).where(Place.parent_id.in_(wuhan)))
    if not district_id:
        return
    area = Place(
        id=CAMPUS_ID, kind="area", parent_id=district_id, description=f"武汉市 · {district}（示例区域）",
        **campus["area"],
    )
    db.add(area)
    db.flush()
    students = _accounts(db, {}, [Profile(**row) for row in campus["students"]])
    on_campus = [NearbyEntry(**row) for row in campus["on_campus"]]
    surroundings = [NearbyEntry(**row) for row in campus["surroundings"]]
    topics = _nearby_topics(db, on_campus + surroundings)
    posts = {}
    for parent_id, entries in [(area.id, on_campus), (district_id, surroundings)]:
        for entry in entries:
            place = Place(
                kind="place", name=entry.place, parent_id=parent_id, lat=entry.lat, lon=entry.lon,
                aliases=campus["aliases"].get(entry.place, []), description=f"武汉市 · {district}（示例地点）",
            )
            db.add(place)
            db.flush()
            posts[entry.place] = _nearby_post(db, entry, place, students[entry.author].id, instant, topics)
    db.flush()
    for name, (handle, message) in campus["replies"].items():
        post = posts[name]
        db.add(RecordComment(
            record_id=post.id, author_id=students[handle].id, body=message,
            created_at=post.created_at + (instant - post.created_at) / 2,
        ))
    db.flush()


def _example_author(db, entry):
    # Use the original message and its parent area to disambiguate colliding user handles.
    source = db.execute(
        select(Place, User).select_from(Record)
        .join(Place, Record.location_id == Place.id).join(User, Record.author_id == User.id)
        .where(
            Place.parent_id == CAMPUS_ID, Place.name == entry.place, Place.status == "active",
            Place.scope == "public", Place.owner_id.is_(None), Record.display_location_id == Place.id,
            Record.body == entry.text, Record.status == "active", Record.version == 1,
            Record.visibility == "public", Record.share_active, User.role == "user", User.status == "active",
        )
    ).all()
    if len(source) != 1:
        return None
    place, author = source[0]
    if not re.fullmatch(rf"{re.escape(entry.author)}(?:_[0-9]+)?", author.handle):
        return None
    return place, author


def campus_signals(db: Session) -> None:
    """On demo sign-in, offer a fresh round only after the last samples expire."""
    from app.modules.places.signals import LIFETIME, PlaceSignal

    instant = now()
    if db.scalar(select(PlaceSignal.revision).where(
        PlaceSignal.sample, PlaceSignal.observed_at > instant - LIFETIME,
    ).limit(1)):
        return
    examples = {
        "自习": ("seat", True, 4),
        "编程": ("power", True, 8),
        "吉他": ("event", True, 3),
        "午餐": ("queue", False, 6),
        "篮球": ("water", True, 12),
        "早餐": ("queue", True, 10),
    }
    campus = json.loads(CAMPUS_FILE.read_text(encoding="utf-8"))
    for entry in (NearbyEntry(**row) for row in campus["on_campus"]):
        if entry.topic not in examples or not (source := _example_author(db, entry)):
            continue
        place, author = source
        topic, state, minutes = examples.pop(entry.topic)
        if db.scalar(select(PlaceSignal.revision).where(
            PlaceSignal.place_id == place.id, PlaceSignal.topic == topic,
            PlaceSignal.observed_at > instant - LIFETIME,
        ).limit(1)):
            continue
        row = db.get(PlaceSignal, (place.id, topic, author.id))
        if row and not row.sample:
            continue
        if not row:
            row = PlaceSignal(place_id=place.id, author_id=author.id, topic=topic, sample=True)
            db.add(row)
        row.state = state
        row.observed_at = instant - timedelta(minutes=minutes)
        row.revision = uid()


def _seed_campus_moments(db: Session, instant: datetime) -> None:
    # Add short-lived follow-ups at existing sample points. Keep all original notes after expiry.
    if not demo_available(db) or not db.get(Place, CAMPUS_ID) or db.get(Record, MOMENTS_ID):
        return
    updates = {
        "吉他": (2, 2, 147, "谱子带了，夹子没带。现在是三瓶矿泉水在替我们翻谱。"),
        "篮球": (2, 5, 170, "人齐了！旁边的半场空出来了，球可以借你们。"),
        "晚霞": (24, 22, 116, "回去翻相册才发现，云把天空分成了两种颜色。新壁纸就它了。"),
    }
    campus = json.loads(CAMPUS_FILE.read_text(encoding="utf-8"))
    entries = [NearbyEntry(**row) for row in campus["on_campus"] if row["topic"] in updates]
    topics = _nearby_topics(db, entries)
    marker = MOMENTS_ID
    for entry in entries:
        source = _example_author(db, entry)
        if not source:
            continue
        place, author = source
        hours, minutes, image, message = updates[entry.topic]
        update = entry._replace(minutes_ago=minutes, text=message, image=image)
        post = _nearby_post(db, update, place, author.id, instant, topics, marker)
        post.share_duration = f"{hours}h"
        post.expires_at = post.created_at + timedelta(hours=hours)
        marker = None
    db.flush()


def _seed_trails(db: Session, instant: datetime) -> None:
    # Deletion is soft. The first inserted row remains the import marker after edits or removal.
    if not demo_available(db) or db.get(Record, TRAIL_ID):
        return
    places = _trail_places(db)
    midnight = instant.astimezone(ZoneInfo("Asia/Shanghai")).replace(
        hour=0, minute=0, second=0, microsecond=0,
    ).astimezone(UTC)
    # An evening installation may already have a complete route from the shared journal.
    today = (
        select(Record.location_id)
        .filter_by(author_id=DEMO_ID, status="active")
        .where(
            Record.occurred_at.between(midnight, instant),
            Record.location_id.in_([place.id for place in places.values()]),
        )
        .distinct()
        .limit(3)
    )
    has_today = len(db.scalars(today).all()) == 3
    first = True
    for occurred, name, body, image in trail_schedule(instant):
        if name not in places or (has_today and occurred >= midnight):
            continue
        record = Record(
            id=TRAIL_ID if first else uid(), author_id=DEMO_ID, location_id=places[name].id,
            body=body, visibility="private", occurred_at=occurred, created_at=occurred,
        )
        if image:
            record.media_ids = [_photo(db, image, DEMO_ID, "record", record.id)]
        db.add(record)
        first = False
    db.flush()


def shared_schedule(instant, handle):
    local = instant.astimezone(ZoneInfo("Asia/Shanghai"))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    # For early installs fit today's walks into the elapsed part of the day, preserving their order.
    latest = max(routes[0][-1].at for routes in SHARED_TRAILS.values())
    end = datetime.combine(local.date(), time.fromisoformat(latest), local.tzinfo)
    scale = min(1, (local - midnight) / (end - midnight))
    for days, entries in SHARED_TRAILS[handle].items():
        day = local.date() - timedelta(days=days)
        for entry in entries:
            occurred = datetime.combine(day, time.fromisoformat(entry.at), local.tzinfo)
            if days == 0:
                occurred = midnight + (occurred - midnight) * scale
            yield entry, occurred.astimezone(UTC)


def shared_sample_friends(db: Session, handles):
    """Match the original sample journals even when display names or handle suffixes change."""
    hidden = blocked_ids(db, db.get(User, DEMO_ID))
    for author in friend_list(db, DEMO_ID):
        handle = re.sub(r"_[0-9]+$", "", author.handle)
        if handle not in handles or author.id in hidden or author.role != "user":
            continue
        # Older demos generated random user IDs and assigned a suffix on handle collisions.
        # Require the original, still-shared journal as evidence of the sample account and grant.
        expected = {entry.text for entry in JOURNALS[handle]}
        shared = db.execute(
            select(Record.body, Record.occurred_at).join(Recipient, Recipient.record_id == Record.id)
            .where(
                Record.author_id == author.id, Record.status == "active", Record.visibility == "selected",
                Recipient.user_id == DEMO_ID, Record.body.in_(expected), Record.share_active,
            )
        ).all()
        if {body for body, _ in shared} != expected:
            continue
        yield author, handle, shared


def _seed_shared_trails(db: Session, instant: datetime) -> None:
    if not demo_available(db) or db.get(Record, SHARED_TRAIL_ID):
        return
    demo = db.get(User, DEMO_ID)
    names = {profile.handle: profile.name for profile in PROFILES}
    if demo.display_name == "江小满":
        demo.display_name = names[DEMO_HANDLE]
        demo.version += 1

    places = _trail_places(db)
    midnight = instant.astimezone(ZoneInfo("Asia/Shanghai")).replace(
        hour=0, minute=0, second=0, microsecond=0,
    ).astimezone(UTC)
    marker = SHARED_TRAIL_ID
    for author, handle, shared in shared_sample_friends(db, SHARED_TRAILS):
        if handle == "linwan" and author.display_name == "林晚":
            author.display_name = names[handle]
            author.version += 1
        has_today = any(utc(when) >= midnight for _, when in shared)
        for entry, occurred in shared_schedule(instant, handle):
            if entry.place not in places:
                continue
            # An evening installation already has the two-day journal ending today.
            if has_today and occurred >= midnight:
                occurred -= timedelta(days=2)
            _journal_entry(db, author, places[entry.place], entry, occurred, [demo], marker)
            marker = None
    db.flush()


def _sample_stay_times(db, places):
    # Update only untouched, originally private sample stops, never a visitor's own check-ins.
    minutes = {
        "新华路街角面包房": 12, "循礼门商场天台": 17, "巷里赣味馆": 43,
        "兰陵路邮电巷": 15, "青苔花房咖啡": 58, "三阳路口袋花园": 22,
        "纸间旧书店": 32, "西北湖绿化广场": 26, "江滩观芦台": 35,
    }
    expected = {
        (entry.text, places[entry.place].id): minutes[entry.place]
        for days, entries in TRAILS.items() if days > 0
        for entry in entries if entry.place in minutes and entry.place in places
    }
    for record in db.scalars(select(Record).where(
        Record.author_id == DEMO_ID, Record.status == "active", Record.visibility == "private",
        Record.version == 1, Record.created_at == Record.occurred_at, Record.duration_minutes.is_(None),
        Record.body.in_([body for body, _ in expected]),
    )):
        duration = expected.get((record.body, record.location_id))
        if duration:
            record.duration_minutes = duration


def _sample_pair_day(db, places):
    if not db.get(Record, TRAIL_ID) or not db.get(Record, SHARED_TRAIL_ID):
        return
    partners = [author for author, _, _ in shared_sample_friends(db, {"linwan"})]
    if len(partners) != 1:
        return
    partner = partners[0]
    # An upgrade must never reinstate a share that either person has withdrawn.
    granted = {entry.text for entry in JOURNALS[DEMO_HANDLE] if entry.audience == "恋人"}
    visible = db.scalars(
        select(Record.body).join(Recipient, Recipient.record_id == Record.id).where(
            Record.author_id == DEMO_ID, Recipient.user_id == partner.id, Record.status == "active",
            Record.visibility == "selected", Record.share_active, Record.body.in_(granted),
        )
    )
    if set(visible) != granted:
        return
    # Both possible schedules include a visit to this reading room. Use the shared time, not today's clock.
    room = places.get("菱角湖书房")
    if not room:
        return
    visits = [e.text for e in JOURNALS["linwan"] + SHARED_TRAILS["linwan"][0] if e.place == room.name]
    stamp = db.scalar(
        select(Record.occurred_at).join(Recipient, Recipient.record_id == Record.id).where(
            Record.author_id == partner.id, Recipient.user_id == DEMO_ID, Record.status == "active",
            Record.visibility == "selected", Record.share_active, Record.display_location_id == room.id,
            Record.body.in_(visits),
        ).order_by(Record.occurred_at.desc())
    )
    if not stamp:
        return
    here = utc(stamp).astimezone(ZoneInfo("Asia/Shanghai"))
    midnight = here.replace(hour=0, minute=0, second=0, microsecond=0)
    author = db.get(User, DEMO_ID)
    for entry, before, reaction in [
        (Entry("", "新华路街角面包房", 52, "店里多了个小烤箱，原地把早餐加了两次热。"), 78, "pat"),
        (Entry("", room.name, 120, "书架最底下还有一排，差点错过最后一本。"), 6, "sticker"),
    ]:
        if entry.place not in places:
            continue
        gap = min(timedelta(minutes=before), (here - midnight) * before / 90)
        _journal_entry(
            db, author, places[entry.place], entry, (here - gap).astimezone(UTC), [partner], reaction=reaction,
        )


def _seed_life(db: Session, instant: datetime) -> None:
    if not demo_available(db) or db.get(Record, LIFE_ID):
        return
    places = _trail_places(db)
    _sample_stay_times(db, places)
    _sample_pair_day(db, places)

    # Keep travel stops out of public discovery while giving the private map its city hierarchy.
    for city, stops in [
        ("长沙", [("太平街巷口", 28.1928, 112.9694), ("湘江边的长椅", 28.1871, 112.9648)]),
        ("南昌", [("百花洲书摊", 28.6802, 115.8911), ("赣江边的台阶", 28.6876, 115.8780)]),
    ]:
        parent = db.scalar(select(Place).filter_by(kind="city", name=city, scope="public", status="active"))
        if not parent:
            parent = Place(name=city, kind="city", aliases=[city + "市"])
            db.add(parent)
            db.flush()
        for name, lat, lon in stops:
            places[name] = Place(
                kind="place", name=name, owner_id=DEMO_ID, scope="private", parent_id=parent.id,
                lat=lat, lon=lon, description=f"{city}（示例地点）",
            )
            db.add(places[name])
    db.flush()

    zone = ZoneInfo("Asia/Shanghai")
    today = instant.astimezone(zone).date()
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=6)
    anniversary = today.replace(day=28) if today.month == 2 and today.day == 29 else today
    one_year = anniversary.replace(year=today.year - 1)
    two_years = anniversary.replace(year=today.year - 2)
    trip = today - timedelta(days=128)
    marker = LIFE_ID
    for day, at, place, minutes, image, body, tag in [
        (last_month, "14:22", "六点半桌游室", 118, 141, "最后一局反超两分。这个比分我能记一年。", "桌游"),
        (last_month, "17:44", "东湖听涛长廊", 35, 199, "骑累了就把车一停，看别人骑。", "骑行"),
        (trip, "13:40", "太平街巷口", 31, 22, "辣得眼泪汪汪，走回去又加了一份。", "旅行"),
        (trip, "18:26", "湘江边的长椅", 48, 198, "小卖部的冰汽水，留到江边才打开。", "晚霞"),
        (one_year, "09:50", "纸间旧书店", 62, 127, "第一次进来，离开的时候背包里多了三本书。", "读书"),
        (one_year, "13:08", "兰陵路邮电巷", 20, 8, "第一次见它还这么小，尾巴已经翘到天上去了。", "猫"),
        (one_year, "17:52", "江滩观芦台", 29, 157, "云好像一大朵棉花糖。", "晚霞"),
        (two_years, "11:08", "百花洲书摊", 27, 122, "找零时老板问要不要用两张旧明信片抵了。要！", "读书"),
        (two_years, "16:20", "赣江边的台阶", 46, 86, "赣江边坐了一会儿，和路过的人轮流给对方拍照。", "旅行"),
    ]:
        if place not in places:
            continue
        occurred = datetime.combine(day, time.fromisoformat(at), zone).astimezone(UTC)
        record = Record(
            id=marker or uid(), author_id=DEMO_ID, location_id=places[place].id, visibility="private",
            duration_minutes=minutes, body=body, occurred_at=occurred, created_at=occurred, topics=[{"name": tag}],
        )
        record.media_ids = [_photo(db, image, DEMO_ID, "record", record.id)]
        db.add(record)
        marker = None
    db.flush()


def _meal_times(plan, instant):
    if not plan.start:
        return []
    zone = ZoneInfo("Asia/Shanghai")
    minutes = 50 if plan.meal == "早餐" else 90
    if plan.days:
        return [dict(kind="weekly", iso_weekday=weekday, start_minute=plan.start,
                     duration_min=minutes, timezone=zone.key) for weekday in plan.days]
    local = instant.astimezone(zone)
    start = datetime.combine(local.date(), time.min, zone) + timedelta(minutes=plan.start)
    if start <= local + timedelta(hours=1):
        start += timedelta(days=1)
    return [dict(kind="once", start_at=start.isoformat(),
                 end_at=(start + timedelta(minutes=minutes)).isoformat(), timezone=zone.key)]


def _sample_meal_chat(db, instant, post_id, author_id):
    # Only seed the fictional pair once. A declined invite or ended chat stays that way.
    low, high = sorted((DEMO_ID, author_id))
    if db.scalar(select(Conversation.id).filter_by(user_low=low, user_high=high)):
        return
    key = pair_key(low, high)
    if db.scalar(select(ContactRequest.id).filter_by(pair_key=key)):
        return
    post = db.get(MatePost, post_id)
    if not post or post.author_id != author_id or post.status != "active" or post.state != "open":
        return
    if author_id in blocked_ids(db, db.get(User, DEMO_ID)):
        return
    from app.modules.social.meal_plans import MealProposal, invitation_text

    local = instant.astimezone(ZoneInfo("Asia/Shanghai"))
    lunch = (local + timedelta(days=1)).replace(hour=12, minute=10, second=0, microsecond=0)
    while lunch.weekday() >= 5:
        lunch += timedelta(days=1)
    card = MealProposal(
        meal_type="午餐", starts_at=utc(lunch), venue="中南路写字楼 · 一楼咖啡店门口",
        note="各付各的，吃完一起走回公司。",
    )
    start = instant - timedelta(minutes=15)
    chat = Conversation(user_low=low, user_high=high, pair_key=key, created_at=start)
    db.add(chat)
    db.flush()
    db.add(ContactRequest(sender_id=DEMO_ID, recipient_id=author_id, post_id=post_id,
                          conversation_id=chat.id, status="accepted", created_at=start))
    messages = [
        (author_id, "我看你也在中南路上班，楼下那家砂锅试过吗？"),
        (DEMO_ID, "还没！我十二点下楼，走过去要多久呀？"),
        (author_id, "五分钟就到，午休来得及。"),
        (author_id, invitation_text(card, "Asia/Shanghai")),
    ]
    invitation_id = uid()
    for index, (sender, body) in enumerate(messages):
        sent = start + timedelta(minutes=3 * index)
        db.add(Message(
            id=invitation_id if index == len(messages) - 1 else uid(),
            conversation_id=chat.id, sender_id=sender, body=body, created_at=sent, read_at=sent,
        ))
    db.flush()
    db.add(MealPlan(id=invitation_id, created_at=instant - timedelta(minutes=6), **card.model_dump()))
    db.flush()


def _seed_meals(db: Session, instant: datetime):
    if not demo_available(db):
        return
    # Recognize sample authors by their original invitation as well as their handle.
    # Imported posts keep their own stable identities across restarts and edits.
    expected = {i.body: i.author for i in INVITATIONS}
    authors = {DEMO_HANDLE: DEMO_ID}
    rows = db.execute(
        select(MatePost.body, User.handle, User.id).join(User, User.id == MatePost.author_id)
        .where(MatePost.body.in_(expected), User.status == "active", User.role == "user")
    )
    for body, handle, user_id in rows:
        name = expected[body]
        if name != DEMO_HANDLE and re.fullmatch(rf"{name}(?:_[0-9]+)?", handle):
            authors[name] = user_id
    venues = dict(db.execute(select(Place.name, Place.id).where(
        Place.name.in_([m.place for m in MEALS if m.place]), Place.owner_id.is_(None),
        Place.scope == "public", Place.status == "active",
    )).all())
    canteen = db.scalar(select(Place.id).where(
        Place.parent_id == CAMPUS_ID, Place.name.contains("食堂"),
        Place.scope == "public", Place.status == "active", Place.owner_id.is_(None),
    ).order_by(Place.id))
    campus = canteen or db.scalar(select(Place.id).filter_by(
        id=CAMPUS_ID, scope="public", status="active", owner_id=None,
    ))
    if campus:
        venues["校园"] = campus
    invitations = {
        str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#meal-" + plan.handle)): plan
        for plan in MEALS
    }
    existing = set(db.scalars(select(MatePost.id).where(MatePost.id.in_(invitations))))
    for index, (key, plan) in enumerate(invitations.items()):
        if key in existing or plan.handle not in authors:
            continue
        if plan.place and plan.place not in venues:
            continue
        created = instant - timedelta(minutes=10 + index * 7)
        post = MatePost(
            id=key, author_id=authors[plan.handle], mode="offline", meal_type=plan.meal,
            node_id=venues.get(plan.place), title=plan.title, body=plan.note, created_at=created,
            topics=resolve_topics(db, [plan.cuisine]), preferences=resolve_topics(db, plan.preferences),
            windows=_meal_times(plan, instant), people_min=2, people_max=2,
        )
        db.add(post)
        db.flush()
        if plan.handle == DEMO_HANDLE and "soupcat" in authors:
            db.add(MateReply(post_id=key, author_id=authors["soupcat"], body="我周六可以，门口见？"))
        if plan.handle == "after_rain":
            db.add(MateReply(post_id=key, author_id=DEMO_ID, body="我在附近，周三中午有空。"))
    db.flush()
    for key, plan in invitations.items():
        if plan.handle == "after_rain" and plan.handle in authors:
            _sample_meal_chat(db, instant, key, authors[plan.handle])


def _discussions(db, people, places, topics, instant, rng):
    others = [user for user in people.values() if user.id != DEMO_ID]
    for index, invitation in enumerate(INVITATIONS):
        author = people[invitation.author]
        created = instant - timedelta(hours=index + 1)
        post = MatePost(
            author_id=author.id, title=invitation.title, body=invitation.body,
            meal_type=next((t for t in invitation.topics if t in ("午餐", "早餐")), "不限餐次")
            if "饭搭子" in invitation.topics else None,
            mode=invitation.mode, created_at=created, topics=[topics[name] for name in invitation.topics],
        )
        db.add(post)
        db.flush()
        replies = rng.sample([user for user in others if user != author], len(invitation.replies))
        for offset, body in enumerate(invitation.replies):
            db.add(MateReply(
                post_id=post.id, author_id=replies[offset].id, body=body,
                created_at=created + timedelta(minutes=5 * (offset + 1)),
            ))
    by_place = {site.name: topics[site.topic] for site in SITES}
    for index, inquiry in enumerate(INQUIRIES):
        asker, author = rng.sample(others, 2)
        created = instant - timedelta(hours=2 * index + 1)
        question = Question(
            asker_id=asker.id, node_id=places[inquiry.place].id, body=inquiry.body,
            topics=[by_place[inquiry.place]], created_at=created,
        )
        db.add(question)
        if inquiry.answer:
            db.flush()
            observed = created + timedelta(minutes=20)
            db.add(Answer(
                author_id=author.id, question_id=question.id, body=inquiry.answer,
                created_at=observed, source="亲自体验",
                observed_date=observed.astimezone(ZoneInfo("Asia/Shanghai")).date(),
            ))


def _seed_photo_stories(db: Session) -> None:
    # Add photos only to the original, untouched sample reviews. A renamed place,
    # an edit or an audience change makes an existing post ineligible.
    if not demo_available(db):
        return
    sets = {
        "book": ("example_cheng", [120, 122, 127]),
        "cafe": ("example_mian", [75, 68, 65]),
        "bike": ("example_mian", [172, 94]),
        "river": ("example_cheng", [83, 87, 89, 100]),
    }
    for key, _, name, address, _, _, body, *_ in SPOTS:
        if key not in sets:
            continue
        handle, numbers = sets[key]
        matches = db.scalars(
            select(Record).join(Place, Place.id == Record.location_id).join(User, User.id == Record.author_id)
            .where(
                User.handle == handle, User.status == "active", User.role == "user",
                Place.name == name, Place.description == address + "（示例地点）", Place.owner_id.is_(None),
                Place.status == "active", Place.scope == "public", Record.display_location_id == Place.id,
                Record.kind == "review", Record.body == body, Record.status == "active", Record.version == 1,
                Record.visibility == "public", Record.expires_at.is_(None),
            )
        ).all()
        if len(matches) != 1 or len(matches[0].media_ids) != 1:
            continue
        record = matches[0]
        record.media_ids = record.media_ids + [
            _photo(db, number, record.author_id, "record", record.id) for number in numbers
        ]
        record.version += 1
    db.flush()


def _start_sample(db: Session, key: str) -> bool:
    # Keep this receipt after a user withdraws, dismisses or deletes an example.
    marker = str(uuid5(NAMESPACE_URL, "https://github.com/indulge136/Trace#" + key))
    if not demo_available(db) or db.get(WriteReceipt, marker):
        return False
    db.add(WriteReceipt(id=marker, actor_id=DEMO_ID, operation="sample", key=key, fingerprint=marker))
    return True


def _seed_place_letters(db: Session, instant: datetime) -> None:
    from app.core import notify
    from app.modules.capsules import Capsule

    if not _start_sample(db, "place-letters"):
        return
    senders = {handle: user for user, handle, _ in shared_sample_friends(db, {"linwan", "chunxiao"})}
    places = _trail_places(db)
    shop = places.get("纸间旧书店")
    if shop and "linwan" in senders:
        visit = db.scalar(select(Record.created_at).filter_by(
            author_id=DEMO_ID, body=JOURNALS[DEMO_HANDLE][2].text, location_id=shop.id,
            status="active", version=1,
        ).limit(1))
        if visit and instant - timedelta(days=80) < utc(visit) <= instant:
            sent = utc(visit) - timedelta(days=3)
            db.add(Capsule(
                sender_id=senders["linwan"].id, owner_id=DEMO_ID, place_id=shop.id,
                created_at=sent, accepted_at=sent + timedelta(minutes=12),
                returned_at=visit, expires_at=sent + timedelta(days=90),
                letter="你还记得那套缺了第三本的漫画吗？\n\n我问过老板了，在二楼楼梯口那排，最下面一格。要是还在，帮我翻到第 42 页。你以前每次看到那一格都要笑半天。",
            ))
    breakfast = places.get("复兴村小笼包")
    if breakfast and "chunxiao" in senders:
        c = Capsule(
            sender_id=senders["chunxiao"].id, owner_id=DEMO_ID, place_id=breakfast.id,
            created_at=instant, expires_at=instant + timedelta(days=90),
            letter="小时候你每次都要点两笼，吃到最后又悄悄往我碗里放两个。\n\n下次一起过早，还点两笼，我帮你吃那两个。",
        )
        db.add(c)
        db.flush()
        notify(db, DEMO_ID, c.sender_id, "capsule", c.id, "给你留了一封地点信，看看要不要收下")
    db.flush()


def _seed_relays(db: Session, instant: datetime) -> None:
    from app.modules.relays import RelayFrame, begin_relay

    def sample_photo(name, body):
        matches = db.execute(
            select(Record, User, Place).select_from(Record)
            .join(Place, Record.display_location_id == Place.id).join(User, Record.author_id == User.id)
            .where(
                Record.location_id == Place.id, Record.status == "active", Record.kind == "note",
                Record.body == body, Record.version == 1, Record.visibility == "public", Record.expires_at.is_(None),
                Place.name == name, Place.scope == "public", Place.status == "active", Place.owner_id.is_(None),
                Place.description.endswith("（示例地点）"), User.role == "user", User.status == "active",
            )
        ).all()
        if len(matches) == 1 and matches[0][0].media_ids and not db.get(RelayFrame, matches[0][0].id):
            return matches[0]
        return None

    if _start_sample(db, "alley-relay"):
        site = next(s for s in SITES if s.name == "黎黄陂路小院")
        first = sample_photo(site.name, site.followup)
        second = sample_photo(site.name, site.body)
        if first and second and first[2].id == second[2].id and second[1].id not in blocked_ids(db, first[1]):
            relay = begin_relay(db, first[0], "这条巷子，你会拍什么？")
            db.add(RelayFrame(relay_id=relay.id, record_id=second[0].id))
            db.flush()

    if not db.get(Place, CAMPUS_ID) or not _start_sample(db, "campus-relay"):
        return
    campus = json.loads(CAMPUS_FILE.read_text(encoding="utf-8"))
    entries = {row["author"]: NearbyEntry(**row) for row in campus["on_campus"] if row.get("image")}
    students = {}
    for handle, entry in entries.items():
        found = sample_photo(entry.place, entry.text)
        if found and found[2].parent_id == CAMPUS_ID and re.fullmatch(rf"{re.escape(handle)}(?:_[0-9]+)?", found[1].handle):
            students[handle] = found
    if "orange_tutor" not in students:
        return
    source, author, place = students["orange_tutor"]
    hidden = blocked_ids(db, author)
    relay = begin_relay(db, source, "今天楼下哪只猫来点名了？")
    replies = [
        ("margin_notes", 7, "举手的这位，算你签到成功。"),
        ("after_bell", 4, "这位答到的声音，隔两栋楼都听得见。"),
        ("late_exposure", 8, "迟到选手从门缝探出半张脸。老师走了没？"),
    ]
    for index, (handle, image, body) in enumerate(replies, 1):
        if handle not in students or students[handle][1].id in hidden:
            continue
        sent = utc(source.created_at) + (instant - utc(source.created_at)) * index / (len(replies) + 1)
        note = entries["orange_tutor"]._replace(minutes_ago=0, image=image, text=body)
        frame = _nearby_post(db, note, place, students[handle][1].id, sent, {})
        frame.topics = source.topics
        db.flush()
        db.add(RelayFrame(relay_id=relay.id, record_id=frame.id))
    db.flush()


def populate(db: Session) -> None:
    """Populate a new instance or upgrade a recognized original sample exactly once."""
    if os.getenv("TRACE_SAMPLE") != "1":
        return
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(78632011)"))
    if db.get(User, DEMO_ID):
        instant = now()
        _seed_trails(db, instant)
        _seed_shared_trails(db, instant)
        _seed_nearby(db, instant)
        _seed_campus(db, instant)
        _seed_campus_moments(db, instant)
        _seed_life(db, instant)
        _seed_meals(db, instant)
        _seed_photo_stories(db)
        _seed_place_letters(db, instant)
        _seed_relays(db, instant)
        return
    if not db.scalar(select(User.id).limit(1)) and not db.scalar(select(Place.id).limit(1)):
        _seed_original(db)

    # Match the original inaccessible accounts and their authored examples together.
    # A normal installation, including one with overlapping names, is never a seed target.
    handles = [profile.handle for profile in PROFILES if profile.handle.startswith("example_")]
    users = db.scalars(select(User).where(User.handle.in_(handles)).filter_by(
        bio="武汉生活 · 示例用户", password_hash="!", status="active", role="user",
    ))
    original = {user.handle: user for user in users}
    if len(original) != len(handles):
        return
    rows = db.execute(
        select(Record, Place).join(Place, Record.location_id == Place.id)
        .where(Record.author_id.in_([u.id for u in original.values()]))
    ).all()
    places = {place.name: place for _, place in rows}
    posts = {place.name: post for post, place in rows}
    if any(name not in posts or posts[name].body != body for _, _, name, _, _, _, body, *_ in SPOTS):
        return

    people = _accounts(db, original)
    _map(db, places)
    names = {site.topic for site in SITES} | {name for plan in INVITATIONS for name in plan.topics}
    topics = {name: resolve_topics(db, [name])[0] for name in sorted(names)}
    instant = now()
    rng = Random(4521)
    _public_posts(db, people, places, topics, posts, instant, rng)
    _friends(db, people, places, instant)
    _discussions(db, people, places, topics, instant, rng)
    db.flush()
    _seed_trails(db, instant)
    _seed_shared_trails(db, instant)
    _seed_nearby(db, instant)
    _seed_campus(db, instant)
    _seed_campus_moments(db, instant)
    _seed_life(db, instant)
    _seed_meals(db, instant)
    _seed_photo_stories(db)
    _seed_place_letters(db, instant)
    _seed_relays(db, instant)
