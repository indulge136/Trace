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


_DAY = re.compile(
    r"工作日|周末|今[天晚早]|明[天晚早]|后天|(?:每|这|本|下)?(?:周|星期|礼拜)[一二三四五六日天1-7]"
)
_PERIODS = {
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
    r"(?<!\d)(\d{1,2}|[零一二三四五六七八九十两]{1,3})\s*(?:[:点时]\s*(半|\d{1,2})?分?|(?=\s*(?:到|至|[-~])))"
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
        except ValueError:
            warnings.append("时间不明确，请手动选择时段")
            return None
        minute = 30 if match[2] == "半" else int(match[2] or 0)
        if hour > 23 or minute > 59:
            warnings.append("请检查时间格式")
            return None
        if period and _PERIODS[period][0] >= 12 and 1 <= hour <= 11:
            if not minutes or hour >= 6 or period not in ("晚上", "晚间", "夜里"):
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
    parts = re.split(r"[,。；;!？]", text)
    if _NEGATION.search(text):
        text = ",".join(part for part in parts if not _NEGATION.search(part))
        warnings.append("含否定的片段已跳过，请核对条件")
    mode = find_mode(text)
    places = [] if mode == "online" else matching_places(db, text)
    if len(places) > 1:
        warnings.append("可能有多个地点，请手动选定一个")
    windows = timing(text, core.now().astimezone(zone), zone, warnings)
    return {
        "mode": mode,
        "node": place_dict(places[0]) if len(places) == 1 else None,
        "topics": matching_topics(db, text),
        "windows": windows,
        "notices": list(dict.fromkeys(warnings)),
    }
