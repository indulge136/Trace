from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from .schedule import TimeRange, Window, ZonedTime


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Mode = Literal["online", "offline", "either"]
MealType = Literal["早餐", "午餐", "下午茶", "晚餐", "夜宵", "不限餐次"]
Recruitment = Literal["open", "paused", "closed"]


class TopicRef(Input):
    id: str | None = None
    name: Name | None = None

    @model_validator(mode="after")
    def one_key(self) -> Self:
        if bool(self.id) == bool(self.name):
            raise ValueError("主题请填写名称或已有的主题编号")
        return self


class AliasInput(Input):
    aliases: list[Name]


class TopicMerge(Input):
    source_id: str
    target_id: str


class TopicUpdate(Input):
    aliases: list[Name] | None = None
    status: Literal["active", "disabled"]
    rank: int = Field(default=0, ge=0, le=100000)


class TemplateInput(Input):
    name: str = Field(min_length=1, max_length=60)
    body: str = Field(default="", max_length=3000)
    mode: Mode = "either"
    topics: list[TopicRef] = Field(default_factory=list)
    preferences: list[TopicRef] = Field(default_factory=list)


class PostPatch(Input):
    meal_type: MealType | None = None
    title: str | None = Field(default=None, max_length=120)
    body: str | None = Field(default=None, min_length=1, max_length=3000)
    mode: Mode | None = None
    node_id: str | None = None
    source_record_id: str | None = None
    people_min: int | None = Field(default=None, gt=0, le=2147483647)
    people_max: int | None = Field(default=None, gt=0, le=2147483647)
    expires_at: AwareDatetime | None = None
    topics: list[TopicRef] | None = Field(default=None, max_length=50)
    preferences: list[TopicRef] | None = Field(default=None, max_length=50)
    windows: list[Window] | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def check_values(self) -> Self:
        if any(getattr(self, key) is None for key in self.model_fields_set & {"mode", "body"}):
            raise ValueError("参与方式和正文不能为空")
        return self


class NewPost(PostPatch):
    body: str = Field(min_length=1, max_length=3000)
    mode: Mode = "either"


class PostStatus(Input):
    status: Recruitment


class Center(Input):
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)


class MateSearch(Input):
    meals_only: bool = False
    meal_type: MealType | None = None
    q: str = Field(default="", max_length=300)
    mode: Literal["all", "online", "offline"] = "all"
    node_id: str | None = None
    center: Center | None = None
    radius_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    sort: Literal["recommended", "latest", "distance"] = "recommended"
    include_ancestor_posts: bool = False
    include_unspecified_location: bool = False
    topic_ids: list[str] = Field(default_factory=list, max_length=50)
    topic_names: list[Name] = Field(default_factory=list, max_length=50)
    topic_match: Literal["any", "all"] = "any"
    preference_ids: list[str] = Field(default_factory=list, max_length=50)
    preference_names: list[Name] = Field(default_factory=list, max_length=50)
    required_preference_ids: list[str] = Field(default_factory=list, max_length=50)
    required_preference_names: list[Name] = Field(default_factory=list, max_length=50)
    time_ranges: list[TimeRange] = Field(default_factory=list, max_length=100)
    min_overlap_min: int = Field(default=0, ge=0, le=5256000)
    include_flexible: bool = False
    author_id: str | None = None
    cursor: str | None = None
    limit: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def validate_filters(self) -> Self:
        if self.node_id and self.center:
            raise ValueError("请在地区和附近半径中选择一种查找方式")
        if bool(self.center) != (self.radius_m is not None):
            raise ValueError("附近检索需要中心坐标和半径")
        if self.sort == "distance" and not self.center:
            raise ValueError("按距离排序前请提供查询中心")
        if sum((span.end_at - span.start_at).days for span in self.time_ranges) > 3660:
            raise ValueError("查询时间过长，请分段查找")
        return self


class MealWeekQuery(ZonedTime):
    filters: MateSearch = Field(default_factory=MateSearch)


class MealDay(TimeRange):
    day: date
    counts: dict[MealType, int] = Field(default_factory=dict)


class MealWeek(Input):
    days: list[MealDay]
    flexible_count: int


class ReplyPatch(Input):
    body: str = Field(min_length=1, max_length=1000)
    topic_id: str | None = None


class NewReply(ReplyPatch):
    root_id: str | None = None
