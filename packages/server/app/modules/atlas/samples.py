"""Two linked, fictional trips for the existing Wuhan demonstration pair only."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core import Place, Record, now, uid, utc
from app.modules.social.relationships import pair_key
from app.samples import DEMO_ID, _photo, demo_available, shared_sample_friends

from .access import DEMO_ATLAS
from .models import Atlas, Duet, DuetFrame, Entry, Interest, OverlapGrant, Plan, Spot, Stop, Trip


def seed(db):
    if not demo_available(db):
        return
    seed_books(db)
    atlas = db.get(Atlas, DEMO_ATLAS)
    if not atlas or atlas.status != "active":
        return
    seed_duets(db, atlas)
    # Only the fictional partner opts in here, only for the original demo lines.
    if db.scalar(select(OverlapGrant).filter_by(atlas_id=atlas.id, user_id=atlas.recipient_id)):
        return
    from app.sample_community import SHARED_TRAILS

    lines = [e.text for entries in SHARED_TRAILS["linwan"].values() for e in entries]
    rows = db.scalars(select(Record).where(
        Record.author_id == atlas.recipient_id, Record.status == "active",
        Record.body.in_(lines), Record.visibility == "selected",
        Record.location_id == Record.display_location_id, Record.version == 1,
    ))
    db.add(OverlapGrant(atlas_id=atlas.id, user_id=atlas.recipient_id,
                        choices={r.id: r.version for r in rows}))


def seed_duets(db, atlas):
    # Stable ids keep a withdrawn or answered prompt in its last state on restart.
    me, friend = atlas.sender_id, atlas.recipient_id
    if me != DEMO_ID:
        return
    examples = [
        ("wuhan-sky-daylight", "拍下你那边的天空", 36, [
            (me, 114, "午休出来透口气，树梢挡住了半边天。"),
            (friend, 104, "我蹲在花坛边拍的，刚好也有一片蓝。"),
        ]),
        ("wuhan-sky", "拍下你那边的天空", 5, [
            (me, 116, "骑车回去的路上，整片都是橘子色。"),
            (friend, 97, "我这里晚了十分钟，已经变成紫色了。"),
        ]),
        ("wuhan-desk", "手边最常用的一件东西", 3, [
            (friend, 68, "每天第一杯，杯子都是同一个。"),
            (me, 127, "书还没看完，已经拿来垫电脑了。"),
        ]),
        ("wuhan-smile", "今天遇到的一点可爱", 0, [
            (friend, 7, "刚抬头就对视了。"),
        ]),
    ]
    for key, prompt, ago, pictures in examples:
        if db.get(Duet, key):
            continue
        start = now() - timedelta(days=ago, minutes=30)
        finish = start + timedelta(minutes=12) if len(pictures) == 2 else None
        db.add(Duet(
            id=key, atlas_id=atlas.id, sender_id=pictures[0][0], prompt=prompt,
            created_at=start, updated_at=finish or start, completed_at=finish,
        ))
        db.flush()
        for index, (author, number, caption) in enumerate(pictures):
            frame_id = uid()
            photo = _photo(db, number, author, "duet", frame_id)
            db.flush()
            db.add(DuetFrame(
                id=frame_id, duet_id=key, author_id=author, photo=photo, caption=caption,
                created_at=finish if index else start,
            ))
        db.flush()


def seed_books(db):
    if db.get(Atlas, DEMO_ATLAS):
        return
    partners = [user for user, _, _ in shared_sample_friends(db, {"linwan"})]
    if len(partners) != 1:
        return
    friend = partners[0]
    key = pair_key(DEMO_ID, friend.id)
    if db.scalar(select(Atlas.id).filter_by(pair_key=key)):
        return
    names = [
        "青苔花房咖啡",
        "纸间旧书店",
        "东湖听涛长廊",
        "江滩观芦台",
        "琴台美术馆外广场",
        "月湖东岸",
        "汉口江滩北门",
        "东湖绿道磨山段",
    ]
    source = {
        p.name: p
        for p in db.scalars(
            select(Place)
            .where(Place.name.in_(names))
            .filter_by(kind="place", scope="public", status="active")
        )
    }
    if not all(name in source for name in names):
        return

    def save(obj):
        db.add(obj)
        db.flush()
        return obj

    a = save(
        Atlas(
            id=DEMO_ATLAS,
            sender_id=DEMO_ID,
            recipient_id=friend.id,
            pair_key=key,
            status="active",
        )
    )
    people = [DEMO_ID, friend.id]
    places = []
    for i, name in enumerate(names):
        p = source[name]
        places.append(
            save(
                Spot(
                    atlas_id=a.id,
                    name=name,
                    public_id=p.id,
                    lat=p.lat,
                    lon=p.lon,
                    city="武汉",
                )
            )
        )
        if i >= 4:
            for user in people if i in (4, 5) else [people[i % 2]]:
                db.add(Interest(place_id=places[-1].id, user_id=user))
    zone = ZoneInfo("Asia/Shanghai")
    today = now().astimezone(zone).date()

    def trip(title, ago):
        day = today - timedelta(days=ago)
        return save(
            Trip(atlas_id=a.id, title=title, start=day, end=day, finished=ago > 0)
        )

    def plan(t, i, **extra):
        return save(
            Plan(trip_id=t.id, place_id=places[i].id, day=t.start, position=i, **extra)
        )

    def visit(t, i, hour, frames, linked=None):
        s = save(
            Stop(
                trip_id=t.id,
                place_id=places[i].id,
                at=utc(datetime.combine(t.start, time(hour), zone)),
                timezone=zone.key,
                day=t.start,
                plan_id=linked.id if linked else None,
            )
        )
        for user, (num, words) in zip(people, frames):
            e = save(Entry(stop_id=s.id, author_id=user, caption=words))
            e.pick = _photo(db, num, user, "atlas", e.id)
            e.photos = [e.pick]
            t.cover = e.pick
        return s

    old = trip("武汉，下雨的那个周末", 95)
    visit(
        old,
        0,
        11,
        [(64, "又坐到了靠窗的老位置。"), (63, "等雨停的时间，刚好够写完一张明信片。")],
        plan(old, 0, status="visited"),
    )
    store = visit(
        old,
        1,
        15,
        [(127, "躲雨时发现了这家小店。"), (121, "下次来找那本旧地图册的下册。")],
    )
    bookmark = plan(
        old,
        2,
        status="missed",
        reason="下雨了，改去书店。等晴天再来看湖。",
        decision="keep",
        alternative_id=store.id,
    )
    later = trip("风从东湖来", 8)
    visit(
        later,
        2,
        10,
        [
            (199, "三个月前的约定，今天终于兑现了。"),
            (104, "那天的雨停了，湖边全是阳光。"),
        ],
        plan(later, 2, status="visited", source_id=bookmark.id),
    )
    visit(
        later,
        3,
        18,
        [(116, "沿着江滩一直走到了日落。"), (157, "这是你按下快门的那一刻。")],
        plan(later, 3, status="visited"),
    )
    plan(later, 7, status="missed", decision="keep", reason="想留出半天一起骑车。")
    plan(trip("下个周末去看展", -6), 4)
