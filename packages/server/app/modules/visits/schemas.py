from datetime import timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.modules.places.schemas import Point


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Question(Input):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,50}$")
    prompt: str = Field(min_length=1, max_length=120)
    type: Literal["text", "queue", "stock", "traffic", "menu", "facility"] = "text"
    priority: bool = False
    evidence: Literal["detail", "photo_or_detail"] = "detail"
    alternative: str = Field(default="", max_length=120)


class Reward(Input):
    unit: Literal["demo_point"]
    amount: int = Field(strict=True, ge=0, le=20)


class Publish(Input):
    place_id: str
    title: str = Field(min_length=1, max_length=60)
    questions: list[Question] = Field(min_length=1, max_length=5)
    timezone: str = "Asia/Shanghai"
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    due_at: AwareDatetime
    planned_visit_at: AwareDatetime | None = None
    private_rule: str = Field(default="", max_length=160)
    max_wait_minutes: int | None = Field(None, ge=1, le=240)
    reward: Reward

    @model_validator(mode="after")
    def validate_task(self):
        public = "".join(
            [self.title, *(q.prompt + q.alternative for q in self.questions)]
        )
        if any(
            word in public
            for word in (
                "五星好评",
                "指定好评",
                "帮我刷评",
                "偷拍",
                "跟踪个人",
                "垫付",
                "代购",
                "加微信",
                "私下转账",
            )
        ):
            raise ValueError("不支持指定评价、偷拍跟踪、代购或线下交易")
        if self.max_wait_minutes is not None and not any(
            q.type == "queue" for q in self.questions
        ):
            raise ValueError("只有排队问题可以设置等候预算")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("目的地时区无效")
        if not timedelta(minutes=30) <= self.ends_at - self.starts_at <= timedelta(
            hours=4
        ) or not timedelta(minutes=15) <= self.due_at - self.ends_at <= timedelta(
            hours=1
        ):
            raise ValueError(
                "观察需 30 至 240 分钟，交付截止应晚于观察结束 15 至 60 分钟"
            )
        if self.planned_visit_at and self.planned_visit_at < self.due_at:
            raise ValueError("请在计划到访前收取报告")
        if (
            len({q.id for q in self.questions}) != len(self.questions)
            or len({q.prompt for q in self.questions}) != len(self.questions)
            or sum(q.priority for q in self.questions) > 1
        ):
            raise ValueError("问题不可重复，关键问题最多一个")
        if any(
            q.evidence == "photo_or_detail" and not q.alternative
            for q in self.questions
        ):
            raise ValueError("拍照题请填写禁拍时的替代要求")
        return self


class ClaimInput(Input):
    independent: Literal[True]


class CheckIn(Input):
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    accuracy: float | None = Field(None, ge=0, le=100000)


class Answer(Input):
    question_id: str
    source: Literal["observed", "asked", "opinion", "unknown", "closed", "no_photo"] = (
        "observed"
    )
    observed_at: AwareDatetime | None = None
    body: str = Field(default="", max_length=500)
    media_ids: list[str] = Field(default_factory=list, max_length=9)
    minutes: int | None = Field(None, ge=0, le=240)


class Delivery(Input):
    claim_id: str
    answers: list[Answer] = Field(max_length=5)


class Review(Input):
    action: Literal["accept", "request_revision"]
    reason: str = Field(default="", max_length=500)
    question_ids: list[str] = Field(default_factory=list, max_length=5)


class Thanks(Input):
    body: str = Field(min_length=1, max_length=100)


class Reason(Input):
    reason: str = Field(min_length=1, max_length=500)


class Verdict(Reason):
    verdict: Literal["accept", "reject"]


class Decision(Input):
    choice: Literal["keep", "change", "cancel", "unsure"]
    outcome: Literal["same", "changed", "conflict", "skipped", "unknown"] = "unknown"
    checks: dict[str, Literal["same", "changed", "conflict", "unknown"]] = Field(
        default_factory=dict, max_length=5
    )


class Search(Input):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    radius: int = Field(3000, ge=100, le=100000)
    cursor: str | None = None
    limit: int = 20
    place_id: str | None = None
    at: AwareDatetime | None = None
    q: str = Field(default="", max_length=80)


class RouteSearch(Input):
    start_id: str | None = Field(None, min_length=1, max_length=100)
    end_id: str | None = Field(None, min_length=1, max_length=100)
    start_point: Point | None = None
    end_point: Point | None = None
    mode: Literal["walking", "driving", "bicycling", "demo"] | None = None
    radius: int = Field(default=500, ge=100, le=2000)
    cursor: str | None = None
    limit: int = Field(default=20, ge=1, le=100)
    at: AwareDatetime | None = None
    q: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def endpoints(self):
        if bool(self.start_id) == bool(self.start_point) or bool(self.end_id) == bool(
            self.end_point
        ):
            raise ValueError("起终点需各提供一个地点或坐标")
        return self


class TaskView(BaseModel):
    id: str
    version: int
    title: str
    status: str
    place: dict
    server_now: AwareDatetime
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    due_at: AwareDatetime
    next_action_at: AwareDatetime | None
    timezone: str
    role: str
    reward: dict
    questions: list[Question]
    allowed_actions: list[str]
    place_photo_id: str | None = None
    distance_m: int | None = None
    private_rule: str | None = None
    max_wait_minutes: int | None = None
    planned_visit_at: AwareDatetime | None = None
    decision: dict | None = None
    thanks_body: str | None = None
    thanked_at: AwareDatetime | None = None
    claim_id: str | None = None
    checked_in_at: AwareDatetime | None = None
    proximity: str | None = None
    reports: list[dict] | None = None
    draft: list[Answer] | None = None
    revision: dict | None = None
    dispute: dict | None = None
    timeline: list[dict] | None = None
    restricted: bool = False


class TaskPage(BaseModel):
    items: list[TaskView]
    next_cursor: str | None = None


class RoutePage(TaskPage):
    path: list[tuple[float, float]]
    length_m: int
    source: Literal["amap", "demo"]
    duration_s: int | None = None
