"""Recruitment availability, evaluated as half-open UTC intervals."""

from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class TimeRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.end_at.astimezone(UTC) <= self.start_at.astimezone(UTC):
            raise ValueError("结束时间要晚于开始时间")
        return self


class ZonedTime(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timezone: str

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError("请选择有效时区") from error
        return value


class OnceWindow(TimeRange, ZonedTime):
    kind: Literal["once"]


class WeeklyWindow(ZonedTime):
    kind: Literal["weekly"]
    iso_weekday: int = Field(ge=1, le=7)
    start_minute: int = Field(ge=0, lt=1440)
    duration_min: int = Field(ge=1, le=1440)
    valid_from: date | None = None
    valid_until: date | None = None
    # A repeated wall time can mean either side of a daylight saving transition.
    fold: Literal[0, 1] | None = None

    @model_validator(mode="after")
    def valid_dates(self) -> Self:
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("每周时段的截止日不能早于开始日")
        if self.valid_from and self.valid_until:
            if (self.iso_weekday - self.valid_from.isoweekday()) % 7 > (
                self.valid_until - self.valid_from
            ).days:
                raise ValueError("有效期内没有所选的星期")
        return self


Window = Annotated[OnceWindow | WeeklyWindow, Field(discriminator="kind")]
Interval = tuple[datetime, datetime]


def merged(intervals: Iterable[Interval]) -> list[Interval]:
    """Combine contiguous spans so the minimum duration applies across their union."""
    result: list[Interval] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def occurrences(window: Window, start: datetime, end: datetime | None) -> Iterator[Interval]:
    """Expand lazily. A caller checking expiry can stop at the first future span."""
    if isinstance(window, OnceWindow):
        first, last = window.start_at.astimezone(UTC), window.end_at.astimezone(UTC)
        if last > start and (end is None or first < end):
            yield first, last
        return

    zone = ZoneInfo(window.timezone)
    # The previous local day can contain the start of an overnight slot.
    earliest = (start - timedelta(minutes=window.duration_min)).astimezone(zone).date()
    lower = max(earliest, window.valid_from or earliest)
    upper = window.valid_until or date.max
    if end:
        upper = min(upper, end.astimezone(zone).date())
    offset = (window.iso_weekday - lower.isoweekday()) % 7
    for days in range(offset, (upper - lower).days + 1, 7):
        day = lower + timedelta(days=days)
        wall = datetime.combine(day, time.min) + timedelta(minutes=window.start_minute)
        local = wall.replace(tzinfo=zone, fold=window.fold or 0)
        first = local.astimezone(UTC)
        if end and first >= end:
            return
        # Spring gaps and unqualified repeated times cannot claim a definite match.
        if first.astimezone(zone).replace(tzinfo=None) != wall:
            continue
        if window.fold is None and local.utcoffset() != local.replace(fold=1).utcoffset():
            continue
        last = first + timedelta(minutes=window.duration_min)
        if last > start:
            yield first, last


def is_expired(windows: Sequence[Window], now: datetime, expires_at: datetime | None) -> bool:
    if expires_at and expires_at <= now:
        return True
    if not windows:
        return False
    return not any(next(occurrences(window, now, expires_at), None) for window in windows)


def next_overlap(
    windows: Sequence[Window],
    requested: Sequence[TimeRange],
    now: datetime,
    expires_at: datetime | None,
    min_minutes: int,
) -> Interval | None:
    minimum = timedelta(minutes=min_minutes)
    queries = merged(
        (max(slot.start_at.astimezone(UTC), now), min(slot.end_at, expires_at) if expires_at else slot.end_at)
        for slot in requested
    )
    for left, right in queries:
        if right - left < minimum:
            continue
        available = merged(
            (max(first, left), min(last, right))
            for window in windows
            for first, last in occurrences(window, left, right)
        )
        for first, last in available:
            if last - first >= minimum:
                return first.astimezone(UTC), last.astimezone(UTC)
    return None
