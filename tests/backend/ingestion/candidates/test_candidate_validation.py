from datetime import date, time

from ingestion.candidates.validation.payload import validate_candidate
from ingestion.contracts import (
    AttendanceMode,
    CandidateOccurrence,
    CandidateRegistration,
    EventCandidatePayload,
    RegistrationScope,
    RegistrationStatus,
    TimePrecision,
)
from ingestion.models import ValidationStatus

REFERENCE_DATA = {
    "classifications": {
        "categories": [{"code": "LEARN", "label": "Learn", "description": ""}],
        "topics": [{"code": "TECH", "label": "Technology", "description": ""}],
        "perks": [],
    },
    "venues": [{"id": 7, "name": "The Arc"}],
}


def test_online_candidate_can_be_ready_without_a_physical_location() -> None:
    candidate = _candidate(
        occurrences=[
            CandidateOccurrence(
                local_ref="online-session",
                start_date=date(2026, 9, 1),
                start_time=time(19),
                time_precision=TimePrecision.EXACT,
                attendance_mode=AttendanceMode.ONLINE,
                meeting_url="https://example.com/meeting",
            )
        ]
    )

    result = validate_candidate(candidate, REFERENCE_DATA)

    assert result.status == ValidationStatus.READY
    assert result.issues == []


def test_business_rule_contradictions_are_returned_as_blocking_issues() -> None:
    candidate = _candidate(
        occurrences=[
            CandidateOccurrence(
                local_ref="session-1",
                start_date=date(2026, 9, 2),
                start_time=time(12),
                end_date=date(2026, 9, 1),
                end_time=time(10),
                time_precision=TimePrecision.EXACT,
                attendance_mode=AttendanceMode.IN_PERSON,
                raw_location="The Arc",
                suggested_venue_ids=[7],
            )
        ],
        registrations=[
            CandidateRegistration(
                scope=RegistrationScope.EVENT,
                name="Register",
                opens_date=date(2026, 8, 10),
                closes_date=date(2026, 8, 9),
            )
        ],
    )

    result = validate_candidate(candidate, REFERENCE_DATA)
    issues = {issue["code"]: issue for issue in result.issues}

    assert result.status == ValidationStatus.REVIEW_REQUIRED
    assert issues["OCCURRENCE_END_BEFORE_START"]["blocks_canonicalization"] is True
    assert issues["REGISTRATION_CLOSE_BEFORE_OPEN"]["blocks_canonicalization"] is True


def test_unsupported_classification_codes_are_retained_for_review() -> None:
    candidate = _candidate(categories=["LEARN", "NOT_SUPPORTED"])

    result = validate_candidate(candidate, REFERENCE_DATA)
    issues = {issue["code"]: issue["path"] for issue in result.issues}

    assert issues["UNSUPPORTED_CLASSIFICATION_CODE"] == "categories"


def test_title_with_only_a_category_is_blocked() -> None:
    bare = EventCandidatePayload(title="Coming soon", categories=["LEARN"])
    priced = bare.model_copy(update={"price": "$18"})

    def blocking_codes(candidate: EventCandidatePayload) -> set[str]:
        issues = validate_candidate(candidate, REFERENCE_DATA).issues
        return {issue["code"] for issue in issues if issue["blocks_canonicalization"]}

    assert blocking_codes(bare) == {"TITLE_ONLY"}
    assert blocking_codes(priced) == set()


def test_registration_status_alone_is_useful_information() -> None:
    def codes(status: RegistrationStatus) -> set[str]:
        registration = CandidateRegistration(scope=RegistrationScope.EVENT, status=status)
        issues = validate_candidate(_candidate(registrations=[registration]), REFERENCE_DATA).issues
        return {issue["code"] for issue in issues}

    assert "REGISTRATION_EMPTY" in codes(RegistrationStatus.UNKNOWN)
    assert "REGISTRATION_EMPTY" not in codes(RegistrationStatus.CLOSED)


def test_occurrence_scoped_registration_requires_a_known_stable_reference() -> None:
    candidate = _candidate(
        registrations=[
            CandidateRegistration(
                scope=RegistrationScope.OCCURRENCE,
                occurrence_ref="missing-session",
                name="Register",
            )
        ]
    )

    result = validate_candidate(candidate, REFERENCE_DATA)

    issue = next(
        issue
        for issue in result.issues
        if issue["code"] == "REGISTRATION_OCCURRENCE_REFERENCE_UNKNOWN"
    )
    assert issue["blocks_canonicalization"] is True


def test_event_registration_that_also_names_a_session_does_not_block_the_candidate() -> None:
    candidate = _candidate(
        registrations=[
            CandidateRegistration(
                scope=RegistrationScope.EVENT, occurrence_ref="session-1", name="Register"
            )
        ]
    )

    result = validate_candidate(candidate, REFERENCE_DATA)

    issue = next(
        issue
        for issue in result.issues
        if issue["code"] == "EVENT_REGISTRATION_HAS_OCCURRENCE_REFERENCE"
    )
    assert issue["blocks_canonicalization"] is False


def test_off_campus_location_is_not_rejected_for_product_eligibility() -> None:
    candidate = _candidate(
        occurrences=[
            CandidateOccurrence(
                local_ref="session-1",
                start_date=date(2026, 9, 1),
                start_time=time(10),
                time_precision=TimePrecision.EXACT,
                attendance_mode=AttendanceMode.IN_PERSON,
                raw_location="National Library, Victoria Street",
            )
        ]
    )

    result = validate_candidate(candidate, REFERENCE_DATA)
    codes = {issue["code"] for issue in result.issues}

    assert "OUTSIDE_NTU_CAMPUS" not in codes
    assert "VENUE_UNRESOLVED" in codes


def test_missing_occurrence_is_review_only_not_a_canonicalization_blocker() -> None:
    result = validate_candidate(_candidate(occurrences=[]), REFERENCE_DATA)

    issue = next(issue for issue in result.issues if issue["code"] == "OCCURRENCE_MISSING")

    assert result.status == ValidationStatus.REVIEW_REQUIRED
    assert issue["blocks_canonicalization"] is False


def test_incomplete_noncontradictory_child_does_not_block_the_candidate() -> None:
    candidate = _candidate(
        occurrences=[
            CandidateOccurrence(
                local_ref="valid-session",
                start_date=date(2026, 9, 1),
                time_precision=TimePrecision.DATE_ONLY,
                attendance_mode=AttendanceMode.IN_PERSON,
                raw_location="The Arc",
            ),
            CandidateOccurrence(
                local_ref="invalid-session",
                time_precision=TimePrecision.EXACT,
                attendance_mode=AttendanceMode.IN_PERSON,
            ),
        ]
    )

    result = validate_candidate(candidate, REFERENCE_DATA)

    assert result.status == ValidationStatus.REVIEW_REQUIRED
    assert result.issues
    assert not any(issue["blocks_canonicalization"] for issue in result.issues)


def test_time_bound_notes_count_as_useful_information_beyond_the_title() -> None:
    candidate = EventCandidatePayload(
        title="Gala",
        notes="Registration has closed; confirmation emails have been sent.",
    )

    result = validate_candidate(candidate, REFERENCE_DATA)

    assert "TITLE_ONLY" not in {issue["code"] for issue in result.issues}


def _candidate(**overrides: object) -> EventCandidatePayload:
    values: dict[str, object] = {
        "title": "Test event",
        "occurrences": [
            CandidateOccurrence(
                local_ref="session-1",
                start_date=date(2026, 9, 1),
                start_time=time(10),
                time_precision=TimePrecision.EXACT,
                attendance_mode=AttendanceMode.IN_PERSON,
                raw_location="The Arc",
                suggested_venue_ids=[7],
            )
        ],
        "source_url": "https://t.me/test/1",
    }
    values.update(overrides)
    return EventCandidatePayload.model_validate(values)
