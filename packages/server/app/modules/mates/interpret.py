"""Local-only suggestions. No drafts, new topics or search history are written."""

import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import core
from app.core import Place, ancestor_ids, place_dict

from .models import Topic, TopicName
from .topics import normalized


class ParseIntent(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    timezone: str = "Asia/Shanghai"
    dining: bool = False


_DAY = re.compile(
    r"每天|工作日|周末|今[天晚早]|明[天晚早]|后天|(?:每|这|本|下)?(?:周|星期|礼拜)[一二三四五六日天1-7]"
)
_PERIODS = {
    "早餐": (7, 9),
    "早饭": (7, 9),
    "过早": (7, 9),
    "下午茶": (14, 17),
    "夜宵": (21, 23),
    "宵夜": (21, 23),
    "凌晨": (0, 6),
    "清晨": (6, 9),
    "早上": (7, 9),
    "上午": (9, 12),
    "中午": (12, 13),
    "午饭": (12, 13),
    "午休": (12, 13),
    "午餐": (12, 13),
    "下午": (14, 17),
    "傍晚": (17, 19),
    "晚饭": (18, 20),
    "晚餐": (18, 20),
    "晚上": (19, 22),
    "晚间": (19, 22),
    "夜里": (20, 23),
}
_CLOCK = re.compile(
    r"(?<!\d)(\d{1,2}|[零一二三四五六七八九十两]{1,3})\s*"
    # “七点一起” means seven o'clock. A lone Chinese minute digit needs an explicit 分.
    r"(?:[:点时]\s*(半|\d{1,2}|[一二三四五六七八九]?十(?:[一二三四五六七八九](?!起))?|"
    r"零[一二三四五六七八九]|[一二三四五六七八九](?=分))?分?|(?=\s*(?:到|至|[-~])))"
)
_NEGATION = re.compile("不要|不想|不考虑|不方便|除了|排除|不去|别选|不接受|不能|避开|不约|不行")


def find_mode(text: str) -> str | None:
    online = bool(re.search("线上|在线|远程|语音|网上|网课", text))
    offline = bool(re.search("线下|同城|面基|见面|附近|当面", text))
    if online and offline:
        return "either"
    return "online" if online else "offline" if offline else None


def matching_places(db: Session, text: str) -> list[Place]:
    rows = db.scalars(select(Place).filter_by(scope="public", status="active").order_by(Place.id))
    found = [
        p
        for p in rows
        if any(len(normalized(name)) > 1 and normalized(name) in text for name in (p.name, *p.aliases))
    ]
    # If both a city and its district are named, retain only the most specific match.
    parent_ids: set[str] = set()
    if len(found) > 1:
        for place in found:
            parent_ids.update(ancestor_ids(db, place.id) - {place.id})
    return [p for p in found if p.id not in parent_ids]


def matching_topics(db: Session, text: str) -> list[dict]:
    names = db.execute(
        select(Topic, TopicName.normalized_name)
        .join(TopicName, Topic.id == TopicName.topic_id)
        .where(Topic.status == "active")
    )
    ranked = sorted(
        ((key, topic) for topic, key in names if key and key in text),
        key=lambda pair: (-len(pair[0]), text.index(pair[0])),
    )
    matches: dict[str, dict] = {}
    remainder = text
    for name, topic in ranked:
        if name in remainder and (len(name) > 1 or text == name):
            matches[topic.id] = {"id": topic.id, "name": topic.name}
            remainder = remainder.replace(name, " ")
    if matches:
        return list(matches.values())[:20]
    # Unknown interests remain editable suggestions and never create directory entries here.
    idea = re.search(
        r"(?:一起|相约|结伴|组队|找人|想要|想)(?:去|来|做|玩|打|练习|练)?([^,。!?、\s]{2,20}?)(?:的?搭子|吧|吗|[。!?,\s]|$)",
        text,
    )
    if not idea:
        idea = re.search(r"找(?:几个|个|一位|一个|些)?([^,。!?、\s]{2,16}?)搭子", text)
    if idea and not _DAY.search(idea[1]) and not find_mode(idea[1]):
        return [{"name": idea[1]}]
    return []


def hour_number(value: str) -> int:
    if value.isdigit():
        return int(value)
    digits = "零一二三四五六七八九"
    value = value.replace("两", "二")
    if value.startswith("零"):
        return digits.index(value[-1])
    if "十" in value:
        prefix, suffix = value.split("十", 1)
        return digits.index(prefix or "一") * 10 + digits.index(suffix or "零")
    return digits.index(value)


def time_span(text: str, warnings: list[str]) -> tuple[int, int] | None:
    period = next((name for name in _PERIODS if name in text), None)
    clocks = list(_CLOCK.finditer(text))
    if not clocks:
        if not period:
            return None
        first, end = _PERIODS[period]
        return first * 60, (end - first) * 60
    minutes = []
    for match in clocks[:2]:
        try:
            hour = hour_number(match[1])
            minute = 30 if match[2] == "半" else hour_number(match[2] or "0")
        except ValueError:
            warnings.append("时间不明确，请手动选择时段")
            return None
        if hour > 23 or minute > 59:
            warnings.append("请检查时间格式")
            return None
        if period and _PERIODS[period][0] >= 12 and 1 <= hour <= 11:
            # In “中午十一点半到一点”, only the end of the range is in the afternoon.
            before_noon = _PERIODS[period][0] == 12 and hour >= 6
            after_midnight = bool(minutes) and hour < 6 and period in ("晚上", "晚间", "夜里", "夜宵", "宵夜")
            if not before_noon and not after_midnight:
                hour += 12
        minutes.append(hour * 60 + minute)
    if len(minutes) == 1:
        warnings.append("只识别到开始时间，暂按两小时，请确认")
        return minutes[0], 120
    duration = (minutes[1] - minutes[0]) % 1440
    if not duration:
        warnings.append("请确认起止时间")
        return None
    return minutes[0], duration


def timing(text: str, now: datetime, zone: ZoneInfo, warnings: list[str]) -> list[dict]:
    text = (
        text.replace("今晚", "今天晚上")
        .replace("明晚", "明天晚上")
        .replace("今早", "今天早上")
        .replace("明早", "明天早上")
    )
    tokens = list(_DAY.finditer(text))
    if not tokens:
        if not time_span(text, warnings):
            return []
        warnings.append("未指定日期，暂按每天，请确认")
        text = "每天" + text
    spans = []
    pending = []
    for i in range(max(1, len(tokens))):
        term = tokens[i][0] if tokens else "每天"
        start = tokens[i].end() if tokens else 0
        stop = tokens[i + 1].start() if i + 1 < len(tokens) else len(text)
        pending.append(term)
        slot = time_span(text[start:stop], warnings)
        if not slot and i + 1 < len(tokens):
            continue
        minute, duration = slot or (0, 1440)
        for label in pending:
            weekdays = {"每天": range(1, 8), "工作日": range(1, 6), "周末": (6, 7)}.get(label)
            if label in ("今天", "明天", "后天"):
                day = now.date() + timedelta(days=("今天", "明天", "后天").index(label))
            elif weekdays is None:
                last = label[-1].replace("天", "日")
                iso = int(last) if last.isdigit() else "一二三四五六日".index(last) + 1
                if label[0] in "本这下":
                    day = now.date() + timedelta(
                        days=iso - now.isoweekday() + (7 if label.startswith("下") else 0)
                    )
                else:
                    weekdays = [iso]
            if weekdays is not None:
                for iso in weekdays:
                    spans.append(
                        dict(
                            kind="weekly",
                            iso_weekday=iso,
                            start_minute=minute,
                            duration_min=duration,
                            timezone=zone.key,
                        )
                    )
            else:
                local = datetime.combine(day, time.min, tzinfo=zone) + timedelta(minutes=minute)
                begin = local.astimezone(UTC)
                finish = begin + timedelta(minutes=duration)
                if local.utcoffset() != local.replace(fold=1).utcoffset() or finish <= now:
                    warnings.append("该时间已过或涉及夏令时切换，请手动确认")
                    continue
                spans.append(
                    dict(
                        kind="once", start_at=begin.isoformat(), end_at=finish.isoformat(), timezone=zone.key
                    )
                )
        pending = []
        if len(spans) > 50:
            warnings.append("时段较多，请手动精简")
            return []
    return spans


_QUIET_MEAL = re.compile(
    r"(?:不(?:太)?(?:想|要求|要|爱|用|必|希望|喜欢|强求|强制|需要|擅长|方便|会|愿意)?|无须|无需)"
    r"(?:和陌生人|一直|刻意|强行|怎么)?(?:聊天|尬聊|硬聊|说话|讲话|寒暄|社交|找话题|聊)"
)
_EXCLUDED_MEAL = re.compile(
    r"(?:不(?:太)?(?:喜欢|想|要|爱|能|考虑|吃|喝|找|去|接受|约)|别选|避开|排除|除了)"
    r".*?(?=[,。;!?]|但|还是|改成|换成|只想|想吃|更想|可以吃|$)"
)


def dining_request(text: str, warnings: list[str]) -> str:
    # Negative wording can describe the kind of company someone wants at the table.
    text = _QUIET_MEAL.sub("不强求聊天", text)
    text = re.sub(r"不(?:太)?想(?:一个人|独自)", "想一起", text)
    text, excluded = _EXCLUDED_MEAL.subn(",", text)
    if excluded:
        warnings.append("含否定的片段已跳过，请核对条件")
    if re.search(r"线上|网上|远程|云吃饭|视频吃饭", text):
        warnings.append("饭约仅支持线下见面，请确认参与方式")
    return text


# The general topic directory also contains games, hobbies, places and personal traits.
# Match only food labels here, in line with the categories offered by the meal board.
_DISHES = re.compile(
    r"江西菜|川菜|湘菜|粤菜|鄂菜|湖北菜|江浙菜|本帮菜|东北菜|新疆菜|云南菜|潮汕菜|客家菜|日料|韩餐|泰国菜|西餐|家常菜|"
    r"食堂|羊排自助|自助餐|火锅|烧烤|烤肉|烤鱼|小龙虾|串串|麻辣烫|冒菜|鸡爪|羊排|牛排|海鲜|汤包|小笼包|饺子|馄饨|"
    r"米粉|炒粉|炒饭|盖饭|煲仔饭|披萨|汉堡|炸鸡|寿司|轻食|沙拉|面食|甜品|面包|咖啡|奶茶|果茶|果汁|精酿|小吃|烘焙"
)
_DISH_ALIASES = {
    "江西菜": "赣菜|赣味|江西小炒",
    "羊排自助": "自助羊排",
    "面食": "汤面|热干面|牛肉面|拉面|拌面|面馆",
    "烤肉": "烧肉|烤排骨",
    "咖啡": "拿铁|手冲|卡布奇诺|奶咖",
    "甜品": "甜点|甜铺|甜食|蛋糕|冰淇淋|双皮奶",
    "烘焙": "点心",
    "小吃": "小食摊",
}


def meal_terms(text: str, topics: list[dict]) -> dict:
    meals = {
        "不限餐次": "不限餐次|餐次不限|哪顿都行",
        "早餐": "早餐|早饭|过早|早茶|早上|早晨|今早|明早|上班前",
        "午餐": "午餐|午饭|中午|午休|午间",
        "夜宵": "宵夜|夜宵|夜里|深夜",
        "晚餐": "晚饭|晚餐|晚上|今晚|明晚|傍晚|下班",
        "下午茶": "下午茶|下午",
    }
    styles = {
        "只约这一顿": "只(?:约|吃)这?一顿|就这?一顿|只约一次|一顿饭的朋友",
        "长期饭搭子": "长期|固定(?:的)?饭搭子|经常一起吃",
        "随和不强求聊天": "不强求聊天|安静地?吃|少说话|互不打扰|各吃各的|各看各的",
        "刚来到这座城市": "刚来|刚到|刚搬[来到]|新来的|初来",
        "慢热": "慢热|i人|社恐|内向",
        "想认识新朋友": "交朋友|认识(?:一下|一些|点)?新朋友|交个朋友|交些朋友",
        "我来带路": "我(?:来|可以|能|负责)?带路|我熟|本地人",
        "各付各的": r"各付各的|各自(?:付|买单|结账|刷卡)|平摊|(?<![a-z])aa(?![a-z])",
    }
    preferences = [name for name, pattern in styles.items() if re.search(pattern, text)]
    if "只约这一顿" in preferences and "长期饭搭子" in preferences:
        preferences.remove("长期饭搭子")
    meal = next((name for name, pattern in meals.items() if re.search(pattern, text)), None)
    known = {t["name"]: t for t in topics if t.get("id") and _DISHES.fullmatch(t["name"])}
    for name, aliases in _DISH_ALIASES.items():
        text = re.sub(aliases, name, text)
    for name in _DISHES.findall(text):
        known.setdefault(name, {"name": name})
    return {
        "meal_type": meal,
        "preferences": [{"name": name} for name in preferences],
        "topics": list(known.values())[:20],
    }


def interpret(db: Session, payload: ParseIntent) -> dict:
    from zoneinfo import ZoneInfoNotFoundError

    try:
        zone = ZoneInfo(payload.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        core.fail(422, "请选择有效时区")
    text = normalized(payload.text)
    if not text:
        core.fail(422, "请输入想一起做的事")
    warnings = []
    if payload.dining:
        text = dining_request(text, warnings)
    if _NEGATION.search(text):
        parts = re.split(r"[,。;!?]", text)
        text = ",".join(part for part in parts if not _NEGATION.search(part))
        warnings.append("含否定的片段已跳过，请核对条件")
    mode = "offline" if payload.dining else find_mode(text)
    places = [] if mode == "online" else matching_places(db, text)
    if len(places) > 1:
        warnings.append("可能有多个地点，请手动选定一个")
    schedule = text
    if payload.dining:
        schedule = re.sub("上班前|早茶|早晨", "早餐", schedule)
        schedule = schedule.replace("午间", "午餐").replace("下班", "晚餐").replace("深夜", "夜宵")
        schedule = re.sub(r"每?周一(?:到|至|-|~)周五", "工作日", schedule)
    windows = timing(schedule, core.now().astimezone(zone), zone, warnings)
    topics = matching_topics(db, text)
    return {
        "mode": mode,
        "node": place_dict(places[0]) if len(places) == 1 else None,
        **(meal_terms(text, topics) if payload.dining else {"topics": topics}),
        "windows": windows,
        "notices": list(dict.fromkeys(warnings)),
    }
