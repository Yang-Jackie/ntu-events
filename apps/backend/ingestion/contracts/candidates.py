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

CANDIDATE_SCHEMA_VERSION = "event-candidate-v5"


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


class CandidateEvidence(StrictModel):
    field: str
    source_path: str
    value: str


class EventCandidatePayload(StrictModel):
    schema_version: Literal["event-candidate-v5"] = CANDIDATE_SCHEMA_VERSION
    observation_type: ObservationType = ObservationType.UNKNOWN
    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(
        default=None,
        description=(
            "Stable summary of what the event or opportunity is and what taking part offers, for "
            "a student deciding whether to go or apply. At most three sentences and 60 words. "
            "Lead with what happens, then what students get: which food, prizes, certificates, "
            "swag, or funding, prerequisites, what to bring, capacity limits. State recurrence "
            "in prose when the source gives a cadence rather than dates, for example 'every "
            "Thursday during term', since occurrences holds only explicitly dated sessions. "
            "Never restate the title, or dates, times, venues, prices, eligibility, and "
            "registration deadlines already carried by other fields. Leave time-bound notices "
            "to notes. Never mention what the source omits; write nothing instead, and leave "
            "genuine uncertainty to ambiguities. Pack related facts into one clause or a comma "
            "list rather than a sentence each, stay in active voice, and cut filler such as "
            "'will be provided' or 'participants can'. Write only what the source supports; "
            "never invent, pad, or infer."
        ),
    )
    notes: str | None = Field(
        default=None,
        description=(
            "Current time-bound notices that help a student attend but may soon stop being "
            "true: entry or day-of logistics, ticket availability such as a flash sale, and "
            "one-off or time-limited offers such as a giveaway tomorrow for those who missed the "
            "event. Closed, full, or extended sign-ups belong to registrations. At most two "
            "sentences and 40 words. State times absolutely using published_at; never write now, "
            "today, tonight, or tomorrow. Null when the message only reports progress or a "
            "wrap-up, such as started, ended, out of stock, a delivery arriving, or tickets sold "
            "so far, or holds only banter or promotion. Never restate description or other "
            "fields; write only what the source supports."
        ),
    )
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
            "price; never assume that it is free."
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
        description="Perk codes the source clearly offers. Empty when it offers none.",
    )
    source_url: str | None = None
    evidence: list[CandidateEvidence] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    overall_confidence: float | None = Field(default=None, ge=0, le=1)
