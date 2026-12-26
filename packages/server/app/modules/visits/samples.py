"""Isolated preview examples. Never attach fictional actions to ordinary accounts."""

from datetime import timedelta

from sqlalchemy import select, text

from app.core import Place, User, now, uid
from app.samples import DEMO_ID, demo_available

from . import schemas as dto
from . import service as s
from .models import Task

SAMPLES = [
    (
        "小满汤面铺",
        "推婴儿车方便进店吗？",
        "正门台阶和侧门坡道分别是什么情况？",
        "facility",
        "正门两级台阶，左侧小门有缓坡，门口没有堆放杂物。",
    ),
    (
        "青苔花房咖啡",
        "靠窗的座位有插座吗？",
        "靠窗长桌附近有几个可用插座？",
        "facility",
        "靠窗长桌下面有两组插座，靠门一边没有。",
    ),
    (
        "纸间旧书店",
        "周末亲子阅读区开放吗？",
        "入口告示的周末开放时间是什么？",
        "text",
        "入口写着周末十点开放，二楼阅读区需要预约。",
    ),
    (
        "麦子慢烘焙",
        "帮我看看今天的面包价签",
        "原味可颂和全麦面包分别多少钱？",
        "menu",
        "柜台价签显示原味可颂 12 元，全麦面包 15 元。",
    ),
    (
        "小院薄底披萨",
        "两人位现在需要排队吗？",
        "请记录现场等位人数，未实际等待请勿推断时长。",
        "queue",
        "门外有三组顾客在等位，没有实际排队。",
    ),
    (
        "月湖骑行驿站",
        "湖边入口有停车架吗？",
        "请描述自行车停放区的位置。",
        "facility",
        "入口东侧有两排停车架，靠近临湖步道。",
    ),
    (
        "猫爪拐角",
        "请看一下店门口的营业时间",
        "周六几点开门？",
        "text",
        "门口告示标注周六上午九点开门。",
    ),
]


def seed(db, refresh=False):
    if not demo_available(db):
        return
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(78632011)"))
    visitor = db.get(User, DEMO_ID)
    for i, (name, title, prompt, kind, answer) in enumerate(SAMPLES):
        key = f"visit-preview-{i}"
        previous = db.get(Task, key)
        if i >= 3 and (refresh or previous):
            continue
        if refresh and not previous:
            continue
        place = db.scalar(
            select(Place).filter_by(
                name=name, kind="place", scope="public", status="active"
            )
        )
        if not place:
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
        else:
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
        t = s.publish(
            db,
            helper if i < 3 else visitor,
            dto.Publish(
                place_id=place.id,
                title=title,
                questions=[
                    dto.Question(id="q1", prompt=prompt, type=kind, priority=True)
                ],
                reward=dto.Reward(unit="demo_point", amount=6 + i),
                starts_at=stamp - timedelta(minutes=1),
                ends_at=stamp + timedelta(minutes=115 + i * 16),
                due_at=stamp + timedelta(minutes=145 + i * 16),
            ),
            key,
        )
        if i < 3:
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
