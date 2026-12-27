from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Invite(Input):
    user_id: str


class AtlasPlaceInput(Input):
    public_id: str | None = None
    name: str = Field("", max_length=80)
    city: str = Field("", max_length=60)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)


class Wish(Input):
    wanted: bool


class PlaceWishInput(Wish):
    public_id: str


class MomentSelection(Wish):
    paired_with: str | None = Field(default=None, min_length=1, max_length=80)


class TripInput(Input):
    title: str = Field(min_length=1, max_length=80)
    start: date
    end: date


class PlanInput(Input):
    place_id: str
    day: date
    source_id: str | None = None


class Revision(Input):
    day: date | None = None
    status: Literal["pending", "missed", "removed"] = "pending"
    decision: Literal["later", "keep", "drop"] = "later"
    reason: str = Field("", max_length=240)
    alternative_id: str | None = None


class Order(Input):
    day: date
    ids: list[str]
    versions: list[int]


class AtlasCheckIn(Input):
    place_id: str
    at: AwareDatetime
    timezone: str = Field("Asia/Shanghai", max_length=64)
    plan_id: str | None = None
    another: bool = False


class Contribution(Input):
    photos: list[str] = Field(default_factory=list, max_length=9)
    pick: str | None = None
    caption: str = Field("", max_length=1000)


class Move(Input):
    photos: list[str] = Field(min_length=1, max_length=9)
    target_id: str
    target_version: int


class Finish(Input):
    cover: str | None = None
    keep: dict[str, int] = Field(default_factory=dict)


class Item(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    version: int


class Person(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    display_name: str
    handle: str
    avatar_id: str | None


class Membership(Item):
    partner: Person
    incoming: bool
    status: Literal["pending", "active"]
    demo: bool


class SharedWish(BaseModel):
    atlas_id: str
    partner: Person
    public_id: str
    name: str
    spot_id: str | None
    wanted: bool
    partner_wants: bool


class AtlasPlace(Item):
    public_id: str | None = None
    name: str
    city: str
    lat: float | None
    lon: float | None
    wishes: list[str]


class AtlasEntry(Item):
    author_id: str
    photos: list[str]
    pick: str | None
    caption: str


class AtlasStop(Item):
    place_id: str
    at: datetime
    timezone: str
    day: date
    plan_id: str | None
    entries: list[AtlasEntry]


class AtlasPlan(Item):
    place_id: str
    day: date
    status: str
    decision: str
    reason: str
    alternative_id: str | None
    source_id: str | None
    next_plan_id: str | None
    later_stop_id: str | None


class AtlasBook(Item):
    title: str
    start: date
    end: date
    finished: bool
    cover: str | None
    plans: list[AtlasPlan]
    stops: list[AtlasStop]


class SharedMoment(BaseModel):
    id: str
    author_id: str
    shared_in_pair: bool
    place_shared: bool = False
    occurred_at: AwareDatetime
    body: str
    media_id: str | None
    expires_at: AwareDatetime | None
    reaction: str | None
    saved: bool
    place_id: str | None
    name: str | None
    lat: float | None
    lon: float | None


class PairCalendarDay(BaseModel):
    day: date
    own_count: int = 0
    friend_count: int = 0
    own_photo: str | None = None
    friend_photo: str | None = None
    expires_at: AwareDatetime | None = None


class PairDay(BaseModel):
    partner: Person
    atlas_id: str | None
    day: date
    previous: date | None
    following: date | None
    moments: list[SharedMoment]
    segments: list[list[str]]


class DuetPhoto(Input):
    photo: str = Field(min_length=1, max_length=80)
    caption: str = Field(default="", max_length=48)


class DuetStart(DuetPhoto):
    prompt: str = Field(min_length=1, max_length=36)


class DuetFrame(BaseModel):
    author_id: str
    photo: str
    caption: str


class AtlasDuet(Item):
    sender_id: str
    prompt: str
    created_at: AwareDatetime
    completed_at: AwareDatetime | None
    frames: list[DuetFrame]


class AtlasMap(BaseModel):
    places: list[AtlasPlace]
    trips: list[AtlasBook]
    duets: list[AtlasDuet] = Field(default_factory=list)
    moments: list[SharedMoment] = Field(default_factory=list)
    crossings: list[tuple[SharedMoment, SharedMoment]] = Field(default_factory=list)
