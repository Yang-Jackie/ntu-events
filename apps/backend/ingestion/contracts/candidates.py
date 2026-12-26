from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from .common import (
    AttendanceMode,
    LocalTime,
    ObservationType,
    OccurrenceStatus,
    RegistrationScope,
    RegistrationStatus,
    StrictModel,
    TimePrecision,
)

CANDIDATE_SCHEMA_VERSION = "event-candidate-v6"

# Extraction reads these as field descriptions, and the canonicalization prompt repeats them.
DESCRIPTION_RULE = (
    "A stable summary of what the event or opportunity is and what taking part offers, for a "
    "student deciding whether to go or apply. At most three sentences and 60 words, in active "
    "voice and without filler such as 'will be provided'. Lead with what happens, then what "
    "students get or need: which food, prizes, certificates, swag, or funding, prerequisites, what "
    "to bring, capacity limits, and recurrence given without dates, such as 'every Thursday during "
    "term'. Never repeat the title or what other fields hold: dates, times, venues, prices, "
    "eligibility, and sign-up deadlines. Leave time-bound notices to notes. Write only what the "
    "source supports, and never mention what it omits."
)
NOTES_RULE = (
    "Current time-bound notices that help a student take part but may soon stop being true: entry "
    "or day-of logistics, ticket availability such as a flash sale, and time-limited offers such "
    "as a giveaway tomorrow for those who missed the event. At most two sentences and 40 words. "
    "State times absolutely using published_at; never write now, today, tonight, or tomorrow. "
    "Closed, full, or extended sign-ups belong to registrations. A post that only reports progress "
    "or a wrap-up, such as started, ended, out of stock, a delivery arriving, or tickets sold so "
    "far, or that holds only banter or promotion, gives no notice."
)


class CandidateOccurrence(StrictModel):
    local_ref: str = Field(min_length=1, max_length=100)
    label: str | None = None
    start_date: date | None = None
    start_time: LocalTime = None
    end_date: date | None = None
    end_time: LocalTime = None
    time_precision: TimePrecision = TimePrecision.UNKNOWN
    is_all_day: bool = False
    attendance_mode: AttendanceMode = AttendanceMode.UNKNOWN
    raw_location: str | None = None
    suggested_venue_ids: list[int] = Field(default_factory=list)
    venue_source_excerpt: str | None = Field(default=None, max_length=1000)
    meeting_url: str | None = None
    status: OccurrenceStatus = OccurrenceStatus.SCHEDULED


class CandidateOrganizer(StrictModel):
    name: str | None = Field(default=None, max_length=255)
    suggested_organizer_id: int | None = None
    source_excerpt: str | None = Field(default=None, max_length=1000)
    role: str | None = Field(default=None, max_length=100)
    is_primary: bool = False


class CandidateRegistration(StrictModel):
    scope: RegistrationScope
    occurrence_ref: str | None = None
    name: str | None = None
    url: str | None = None
    opens_date: date | None = None
    opens_time: LocalTime = None
    closes_date: date | None = None
    closes_time: LocalTime = None
    instructions: str | None = None
    status: RegistrationStatus = Field(
        default=RegistrationStatus.UNKNOWN,
        description=(
            "CLOSED or FULL only when the source says sign-ups have closed or filled up, and OPEN "
            "when it says they are open or have reopened. Otherwise UNKNOWN: give a future "
            "opening or a deadline as opens_date or closes_date instead."
        ),
    )


class EventCandidatePayload(StrictModel):
    schema_version: Literal["event-candidate-v6"] = CANDIDATE_SCHEMA_VERSION
    observation_type: ObservationType = ObservationType.UNKNOWN
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(
        default=None,
        description=f"{DESCRIPTION_RULE} Leave genuine uncertainty to ambiguities.",
    )
    notes: str | None = Field(default=None, description=NOTES_RULE)
    occurrences: list[CandidateOccurrence] = Field(default_factory=list)
    organizers: list[CandidateOrganizer] = Field(default_factory=list)
    registrations: list[CandidateRegistration] = Field(default_factory=list)
    audience_notes: str | None = Field(
        default=None,
        description=(
            "Who can take part, only when the source limits it, as a short phrase such as 'Hall "
            "XI residents', 'NTU students only', or 'Year 1 and 2 students'. Null when the source "
            "states no limit."
        ),
    )
    price: str | None = Field(
        default=None,
        description=(
            "What taking part costs, only when the source states it, as a short phrase such as "
            "'$18', '$10 for members, $15 for others', or 'Free'. Null when the source gives no "
            "price."
        ),
    )
    categories: list[str] = Field(
        default_factory=list,
        description="Every category code from reference_data that fits; usually one or two.",
    )
    topics: list[str] = Field(
        default_factory=list,
        description="Topic codes for the subject matter. Empty when no supported topic fits.",
    )
    perks: list[str] = Field(
        default_factory=list,
        description=(
            "Every perk code the source offers. Food, drinks, gifts, prizes, and draws count even "
            "when they are mentioned only in passing."
        ),
    )
    source_url: str | None = None
    ambiguities: list[str] = Field(default_factory=list)
    overall_confidence: float | None = Field(default=None, ge=0, le=1)
