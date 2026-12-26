"""Isolated preview examples. Never attach fictional actions to ordinary accounts."""

from datetime import timedelta

from sqlalchemy import select, text

from app.core import Place, User, blocked, now, uid
from app.samples import DEMO_ID, _photo, demo_available

from . import schemas as dto
from . import service as s
from .models import Claim, Task

# Keys also identify the original tasks and their preview accounts across restarts.
# Place, title, prompt, question type, points, observation minutes, optional demo reply.
SAMPLES = {
    0: (
        "小满汤面铺",
        "推婴儿车方便进店吗？",
        "正门台阶和侧门坡道分别是什么情况？",
        "facility",
        6,
        115,
        None,
    ),
    1: (
        "青苔花房咖啡",
        "靠窗的座位有插座吗？",
        "靠窗长桌附近有几个可用插座？",
        "facility",
        7,
        131,
        None,
    ),
    2: (
        "纸间旧书店",
        "周末亲子阅读区开放吗？",
        "入口告示的周末开放时间是什么？",
        "text",
        8,
        147,
        None,
    ),
    3: (
        "麦子慢烘焙",
        "帮我看看今天的面包价签",
        "原味可颂和全麦面包分别多少钱？",
        "menu",
        9,
        163,
        "柜台价签显示原味可颂 12 元，全麦面包 15 元。",
    ),
    4: (
        "小院薄底披萨",
        "两人位现在需要排队吗？",
        "请记录现场等位人数，未实际等待请勿推断时长。",
        "queue",
        10,
        179,
        "门外有三组顾客在等位，没有实际排队。",
    ),
    5: (
        "月湖骑行驿站",
        "湖边入口有停车架吗？",
        "请描述自行车停放区的位置。",
        "facility",
        11,
        195,
        "入口东侧有两排停车架，靠近临湖步道。",
    ),
    6: (
        "猫爪拐角",
        "请看一下店门口的营业时间",
        "周六几点开门？",
        "text",
        12,
        211,
        "门口告示标注周六上午九点开门。",
    ),
    7: (
        "首义广场",
        "带老人逛广场，哪里能坐下歇脚？",
        "从广场入口往里走，最近一排有靠背的长椅在哪边？",
        "facility",
        8,
        125,
        None,
    ),
    8: (
        "水果湖菜市场",
        "想带点藕回家，莲藕怎么卖？",
        "麻烦看一两家摊位的价签，粉藕和脆藕各多少钱一斤？",
        "menu",
        10,
        90,
        None,
    ),
    9: (
        "沙湖公园西门",
        "西门能直接推轮椅进公园吗？",
        "从人行道到湖边步道有没有台阶？如果有坡道，请说说入口在哪侧。",
        "facility",
        12,
        165,
        None,
    ),
    10: (
        "东湖听涛长廊",
        "湖边长廊现在适合拍合照吗？",
        "长廊临水一侧现在人多吗？有没有一段能停下来拍照又不挡路？",
        "traffic",
        9,
        75,
        None,
    ),
    11: (
        "四新南路咖啡角",
        "临时开个线上会，店里有安静的角落吗？",
        "请听听靠里座位的背景音乐和人声，再看看有没有空的单人桌。",
        "text",
        8,
        85,
        None,
    ),
    12: (
        "墨水湖樱花堤",
        "环湖散步会碰到施工围挡吗？",
        "沿堤步道目前能连续通行吗？若有封闭，请说一下绕行指示的位置。",
        "traffic",
        14,
        195,
        None,
    ),
    13: (
        "钟家村蛋糕房",
        "今天还能买到四寸生日蛋糕吗？",
        "冷柜里有哪些四寸整蛋糕可以直接带走？请注明口味和标价。",
        "stock",
        10,
        105,
        None,
    ),
    14: (
        "琴台美术馆外广场",
        "没预约，现场还有入馆名额吗？",
        "请看看入口公告，现场取号是否开放、在哪里取号？",
        "text",
        12,
        135,
        None,
    ),
    15: (
        "江汉路小剧场",
        "拖着行李赶场，剧场能寄存吗？",
        "入口附近有没有能放下 20 寸行李箱的寄存柜？怎么收费？",
        "facility",
        12,
        145,
        None,
    ),
    16: (
        "三阳路口袋花园",
        "想在花园歇一会儿，树荫下还有空座吗？",
        "请看看靠近花园入口的长椅，有没有两个人能并排坐的空位？",
        "traffic",
        6,
        65,
        None,
    ),
    17: (
        "汉口江滩北门",
        "江滩北门能骑自行车进去吗？",
        "入口标牌对自行车通行有什么规定？需要推行或停在门外吗？",
        "traffic",
        9,
        185,
        None,
    ),
    18: (
        "万松园烧肉屋",
        "四人桌现在排到几号了？",
        "请看一下叫号屏，四人桌目前在叫几号、前面还有几桌？",
        "queue",
        15,
        60,
        None,
    ),
    19: (
        "复兴村小笼包",
        "鲜肉小笼包还有现成的吗？",
        "窗口现在有哪些馅的小笼包在售？鲜肉的能直接买走吗？",
        "stock",
        7,
        80,
        None,
    ),
    20: (
        "民众乐园放映厅",
        "想看原声电影，今天还有哪几场？",
        "请看排片表，今天还有哪些标注为原声字幕的场次？分别几点开始？",
        "text",
        10,
        155,
        None,
    ),
    21: (
        "古田四路花鸟街",
        "想挑一盆能带上火车的小多肉",
        "帮忙看看街口花摊有没有手掌大小的带盆多肉，单盆标价多少？",
        "stock",
        8,
        175,
        None,
    ),
    22: (
        "仁寿路社区面馆",
        "不吃辣，想看看清汤面有哪些选择",
        "菜单上有哪些不放辣的汤面？请记一下品名和小碗价格。",
        "menu",
        7,
        115,
        None,
    ),
    23: (
        "汉西路做饭教室",
        "明天想学做热干面，还有体验课吗？",
        "请看看门口课表有没有明天的热干面体验课，几点开始、单人多少钱？",
        "text",
        13,
        215,
        None,
    ),
    24: (
        "街道口耳机体验馆",
        "店里可以试听头戴式降噪耳机吗？",
        "试听区有哪些头戴式降噪耳机可以上手？请记录一两款样机型号。",
        "stock",
        11,
        160,
        None,
    ),
    25: (
        "东湖绿道磨山段",
        "双人自行车还要排队租吗？",
        "租车点还有空闲的双人车吗？如果需要排队，现在有几组人在等？",
        "queue",
        16,
        95,
        None,
    ),
    26: (
        "光谷步行街甜筒站",
        "想吃双拼甜筒，今天能选哪些口味？",
        "请看一下今日供应牌，可以双拼的口味有哪些？双拼比单味贵多少？",
        "menu",
        6,
        110,
        None,
    ),
}


# Profiles correspond to the stable visit-preview slots above. Only the original
# non-login preview accounts are eligible for the one-time avatar upgrade.
OBSERVERS = [
    ("江汉路遛娃人", 15, "周末带娃出门，一直在收集有坡道的小店。"),
    ("薄荷美式", 75, "在武汉找一家能安静剪片子的咖啡馆。"),
    ("给月亮写信", 126, "逛书店的时候会多带一个布袋。"),
    ("可颂边边", 51, "早八之前能吃上热面包就好。"),
    ("栗子不放糖", 9, "经常路过万松园，看到排队就换一家。"),
    ("江边换挡", 172, "夜骑一般在桥下折返。"),
    ("一只小满", 4, "在家剪照片，在外面拍猫。"),
    ("木棉慢走", 114, "喜欢跟家里人一起散步。"),
    ("莲藕要粉的", 48, "学我妈煨汤第三次，还在练。"),
    ("南湖风筝", 13, "绕湖走半圈，找块草地坐一坐。"),
    ("盐汽水冰一点", 160, "朋友聚会的常驻摄影。"),
    ("北岸有风", 131, "做设计，电脑跟着我到处跑。"),
    ("早起十分钟", 167, "偶尔晨跑，经常起晚。"),
    ("柚子卷", 57, "喜欢奶油少一点、草莓多一点。"),
    ("蓝色颜料", 156, "周末逛展，回家画两笔。"),
    ("小鹿买票了", 162, "第三排靠过道。"),
    ("阿棠", 199, "晚饭后在汉口散步。"),
    ("河边晒背", 97, "今天的日落在几点？"),
    ("焦糖小排", 42, "烤肉要配凉面。"),
    ("林十七", 21, "早起就是为了过早。"),
    ("捡到一格胶片", 165, "喜欢老放映机的声音。"),
    ("一盆葱", 109, "在阳台种点能吃的。"),
    ("巷口过早", 25, "嗦粉吃面不挑。"),
    ("饭团没捏好", 37, "下班后在家研究两人餐。"),
    ("晚班电台", 147, "歌单里一半是现场版。"),
    ("风里转弯", 174, "慢骑，看见好风景就停车。"),
    ("柠檬海盐", 61, "两球起步，脆筒优先。"),
]


def fill_observer_profiles(db):
    slots = {f"observer-visit-preview-{i}": i for i in range(len(OBSERVERS))}
    originals = select(User).where(User.id.in_(slots)).filter_by(
        password_hash="!", avatar_id=None, status="active", role="user"
    )
    for helper in db.scalars(originals):
        i = slots[helper.id]
        if helper.handle != f"v_visit_preview_{i}" or helper.display_name != f"武汉体验员{i + 1}" or helper.bio:
            continue
        name, photo, bio = OBSERVERS[i]
        helper.display_name = name
        helper.bio = bio
        helper.avatar_id = _photo(db, photo, helper.id, "avatar", helper.id)


def seed_received_letter(db, visitor):
    key = "visit-preview-thanks"
    park = db.get(Task, "visit-preview-9")
    original = db.get(Task, "visit-preview-4")
    sender = db.get(User, "observer-visit-preview-4")
    if (
        db.get(Task, key)
        or not park
        or not original
        or not sender
        or sender.password_hash != "!"
        or sender.handle != "v_visit_preview_4"
        or sender.status != "active"
        or original.helper_id != sender.id
        or original.requester_id != visitor.id
        or blocked(db, visitor.id, sender.id)
        or db.scalar(select(Claim.id).filter_by(active_helper=visitor.id))
    ):
        return
    place = db.get(Place, park.place_id)
    if not place or place.name != SAMPLES[9][0] or place.scope != "public" or place.status != "active" or place.kind != "place":
        return
    stamp = now()
    task = s.publish(
        db,
        sender,
        dto.Publish(
            place_id=place.id,
            title="从西门推轮椅到湖边，走哪条路方便？",
            questions=[dto.Question(id="q1", prompt="有没有能一直走到水边的无台阶路线？", type="facility")],
            reward=dto.Reward(unit="demo_point", amount=0),
            starts_at=stamp - timedelta(minutes=1),
            ends_at=stamp + timedelta(minutes=45),
            due_at=stamp + timedelta(minutes=75),
        ),
        key,
    )
    s.take(db, task, visitor.id, dto.ClaimInput(independent=True), stamp)
    s.check_in(db, task, visitor.id, dto.CheckIn(), stamp)
    s.deliver(
        db,
        task,
        visitor.id,
        dto.Delivery(
            claim_id=s.claim_of(db, task).id,
            answers=[dto.Answer(
                question_id="q1",
                body="西门进去右转就是缓坡。我沿着这条路走到湖边，全程没有台阶。",
                observed_at=stamp,
            )],
        ),
        stamp,
        False,
    )
    s.finish(db, task, "accepted", sender.id)
    s.send_thanks(db, task, "原来右边那条小路一直通到水边！这下能推外婆去湖边看鸟了，谢谢你特意走了一趟。", stamp)


def seed(db, refresh=False):
    if not demo_available(db):
        return
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(78632011)"))
    visitor = db.get(User, DEMO_ID)
    for i, (name, title, prompt, kind, points, minutes, answer) in SAMPLES.items():
        public_request = answer is None
        key = f"visit-preview-{i}"
        previous = db.get(Task, key)
        if not public_request and (refresh or previous):
            continue
        if refresh and not previous:
            continue
        if previous:
            helper = db.get(User, "observer-" + key)
            if (
                not helper
                or helper.status != "active"
                or previous.requester_id != helper.id
            ):
                continue
            latest = db.scalar(
                select(Task)
                .filter_by(requester_id=helper.id)
                .order_by(Task.created_at.desc())
            )
            if latest.status != "expired":
                continue
            # Replacement has its own identity. Never reset a user's order or ledger.
            key = uid()
        place = db.scalar(
            select(Place).filter_by(
                name=name, kind="place", scope="public", status="active"
            )
        )
        if not place:
            continue
        if not previous:
            helper = User(
                id="observer-" + key,
                handle="v_" + key.replace("-", "_"),
                display_name="武汉体验员" + str(i + 1),
                password_hash="!",
            )
            if db.scalar(select(User.id).filter_by(handle=helper.handle)):
                continue
            db.add(helper)
            db.flush()
        stamp = now()
        end = stamp + timedelta(minutes=minutes)
        t = s.publish(
            db,
            helper if public_request else visitor,
            dto.Publish(
                place_id=place.id,
                title=title,
                questions=[
                    dto.Question(id="q1", prompt=prompt, type=kind, priority=True)
                ],
                reward=dto.Reward(unit="demo_point", amount=0 if public_request and i % 3 == 1 else points),
                starts_at=stamp - timedelta(minutes=1),
                ends_at=end,
                due_at=end + timedelta(minutes=30),
            ),
            key,
        )
        if public_request:
            continue
        s.take(db, t, helper.id, dto.ClaimInput(independent=True), stamp)
        if i == 3:
            continue
        s.check_in(db, t, helper.id, dto.CheckIn(), stamp)
        s.deliver(
            db,
            t,
            helper.id,
            dto.Delivery(
                claim_id=s.claim_of(db, t).id,
                answers=[dto.Answer(question_id="q1", body=answer, observed_at=stamp)],
            ),
            stamp,
            False,
        )
        if i == 5:
            s.finish(db, t, "accepted", visitor.id)
        if i == 6:
            s.dispute(db, t, "需要核对是否为周末营业公告", stamp, visitor.id)
    if not refresh:
        fill_observer_profiles(db)
        seed_received_letter(db, visitor)
