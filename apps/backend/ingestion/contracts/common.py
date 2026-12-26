from datetime import time, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, WithJsonSchema


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _normalize_singapore_wall_clock(value: time | None) -> time | None:
    """Canonicalize an explicit Singapore offset without changing clock or date."""
    if value is not None and value.utcoffset() == timedelta(hours=8):
        return value.replace(tzinfo=None)
    return value


def _require_singapore_wall_clock(value: time | None) -> time | None:
    """Reject non-Singapore offsets that cannot be converted without a date."""
    if value is not None and value.tzinfo is not None:
        raise ValueError(
            "Times must be offset-free Singapore wall-clock values or use the +08:00 offset."
        )
    return value


LocalTime = Annotated[
    time | None,
    AfterValidator(_normalize_singapore_wall_clock),
    AfterValidator(_require_singapore_wall_clock),
    # RFC 3339 `format: time` describes offset-bearing values, which conflicts
    # with our model prompts. Narrow generation without changing runtime parsing
    # of stored payloads (including the supported +08:00 normalization).
    WithJsonSchema(
        {
            "anyOf": [
                {
                    "type": "string",
                    "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$",
                    "description": "Singapore local wall-clock time HH:MM:SS, without a suffix.",
                },
                {"type": "null"},
            ]
        }
    ),
]


# Shared by the extraction and canonicalization prompts. LocalTime's pattern enforces the format.
TIME_RULE = (
    "Dates and times are Singapore local (Asia/Singapore, UTC+08:00). Convert a time only when the "
    "source names another timezone, and move the date if it rolls over: 20:00 UTC is 04:00 the "
    "next day. Work out relative dates from published_at."
)
CLOSING_DATE_RULE = (
    "A closing date is when sign-ups end. The end of an early-bird or other limited offer is not a "
    "closing date, so put it in notes."
)
# Decides what is one Event with several occurrences and what is several Events.
SERIES_RULE = """\
- Activities that share one registration are occurrences of one Event, titled after the whole series
  or programme and never after one session. A general website is not a shared registration, and
  neither is a link reused for a new edition.
- Otherwise, each workshop, talk, or episode in a series is its own Event. Its title names both the
  series and that session, such as "AI Workshop Series: Computer Vision".
- Parts of one thing are occurrences of one Event even when they have separate registrations or
  none: rounds or days of a competition, a programme that students join as a whole, or the same
  activity on different days."""


class TimePrecision(StrEnum):
    EXACT = "EXACT"
    APPROXIMATE = "APPROXIMATE"
    DATE_ONLY = "DATE_ONLY"
    UNKNOWN = "UNKNOWN"


class OccurrenceStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class AttendanceMode(StrEnum):
    IN_PERSON = "IN_PERSON"
    ONLINE = "ONLINE"
    HYBRID = "HYBRID"
    UNKNOWN = "UNKNOWN"


class RegistrationScope(StrEnum):
    EVENT = "EVENT"
    OCCURRENCE = "OCCURRENCE"


class RegistrationStatus(StrEnum):
    UNKNOWN = "UNKNOWN"
    NOT_OPEN = "NOT_OPEN"
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    FULL = "FULL"
    CANCELLED = "CANCELLED"


class ObservationType(StrEnum):
    EVENT_ANNOUNCEMENT = "EVENT_ANNOUNCEMENT"
    EVENT_FOLLOW_UP = "EVENT_FOLLOW_UP"
    UNKNOWN = "UNKNOWN"
