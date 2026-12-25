"""Opt-in example content. User names, venues and experiences are fictitious."""

from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core import Place, Record, User, now
from app.media import bind_media, save_image
from app.modules.mates import MatePost, MateReply, resolve_topics
from app.modules.places import Answer, Question

MEDIA = Path(__file__).parent / "sample_media"
# The map uses WGS84. Only the nine leaf nodes have markers.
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


def populate(db: Session) -> None:
    """Fill an empty sample instance once. Existing installations are left intact."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(78632011)"))
    if db.scalar(select(User.id).limit(1)) or db.scalar(select(Place.id).limit(1)):
        return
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
        # A disabled hash has no valid login credential. A visitor registers a distinct account.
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
