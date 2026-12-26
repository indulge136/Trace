from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Point(Input):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180, validation_alias=AliasChoices("lon", "lng"))


class Bounds(Input):
    west: float = Field(ge=-180, le=180)
    east: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    north: float = Field(ge=-90, le=90)

    @model_validator(mode="after")
    def check_latitudes(self):
        if self.south > self.north:
            raise ValueError("地图范围的南北边界有误")
        return self


Name = Annotated[str, Field(min_length=1, max_length=100)]


class Aliases(Input):
    aliases: list[Name] = Field(default_factory=list, max_length=20)


class PlaceFields(Input):
    point: Point | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    description: str = Field("", max_length=1000)

    @model_validator(mode="after")
    def check_point(self):
        if self.point:
            if self.lat is not None or self.lon is not None:
                raise ValueError("请使用一种坐标格式")
            self.lat, self.lon = self.point.lat, self.point.lon
        if (self.lat is None) != (self.lon is None):
            raise ValueError("请同时提供经纬度")
        return self


class NewPlace(PlaceFields, Aliases):
    name: Name
    kind: Literal["city", "area", "place"]
    parent_id: str | None = None
    provider: str | None = Field(None, max_length=70)
    external_id: str | None = Field(None, max_length=200)
    scope: Literal["public", "private"] = "public"


class UpdatePlace(PlaceFields):
    name: Name | None = None
    aliases: list[Name] = Field(default_factory=list, max_length=20)
    parent_id: str | None = None


class Merge(Input):
    source_id: str
    target_id: str


DiscoverySort = Literal["hot", "latest", "unanswered", "distance", "pending"]


class Discovery(Input):
    node_id: str | None = None
    bounds: Bounds | None = None
    center: Point | None = None
    radius_m: int | None = Field(None, ge=1, le=250000)
    topic_ids: list[str] = Field(default_factory=list, max_length=20)
    kind: Literal["city", "area", "place", "review", "note", "all"] | None = None
    sort: DiscoverySort = "hot"
    q: str = Field("", max_length=200)
    cursor: str | None = None
    limit: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def validate_region(self):
        if self.bounds and self.radius_m is not None:
            raise ValueError("地图视野与半径筛选请任选一种")
        if (self.radius_m is not None or self.sort == "distance") and not self.center:
            raise ValueError("按距离查找需要中心点")
        return self


class DiscoveryFeed(Discovery):
    sort: Literal[DiscoverySort, "nearby"] = "hot"

    @model_validator(mode="after")
    def validate_nearby(self):
        if self.sort == "nearby" and (self.center is None or self.radius_m is None):
            raise ValueError("查看附近需要中心点和搜索半径")
        return self


class Message(Input):
    body: str = Field(min_length=1, max_length=2000)


class QuestionInput(Message):
    node_id: str
    due_at: AwareDatetime | None = None
    topics: list[str | dict[str, str]] = Field(default_factory=list, max_length=20)
    media_ids: list[str] = Field(default_factory=list, max_length=9)


class QuestionChange(Input):
    body: str | None = Field(None, min_length=1, max_length=2000)
    due_at: AwareDatetime | None = None
    topics: list[str | dict[str, str]] | None = Field(None, max_length=20)
    media_ids: list[str] | None = Field(None, max_length=9)


class QuestionStatus(Input):
    status: Literal["open", "closed"]
    due_at: AwareDatetime | None = None


class AnswerInput(Message):
    source: str | None = Field(None, max_length=100)
    observed_date: date | None = None
    media_ids: list[str] = Field(default_factory=list, max_length=9)


class AnswerChange(Input):
    body: str | None = Field(None, min_length=1, max_length=2000)
    source: str | None = Field(None, max_length=100)
    observed_date: date | None = None
    media_ids: list[str] | None = Field(None, max_length=9)
