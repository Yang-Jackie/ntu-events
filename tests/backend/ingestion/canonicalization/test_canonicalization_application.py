from datetime import date, time

import pytest
from events.models import (
    Event,
    EventObservation,
    EventPurpose,
    EventRevision,
    EventSourceLink,
)
from ingestion.canonicalization.application.service import apply_canonicalization_plan
from ingestion.canonicalization.decisions.projection import automatic_add_proposal
from ingestion.canonicalization.workflow import canonicalize_candidate
from ingestion.contracts import (
    AttendanceMode,
    CandidateControlledValues,
    CandidateOccurrence,
    CandidateRegistration,
    CanonicalClassificationChange,
    CanonicalEventCreate,
    CanonicalEventFieldChange,
    CanonicalizationAction,
    CanonicalizationProposal,
    CanonicalOccurrenceChange,
    CanonicalRegistrationChange,
    CanonicalRegistrationValue,
    ClassificationKind,
    ClassificationOperation,
    EventField,
    FieldOperation,
    ObjectOperation,
    OccurrenceField,
    RegistrationScope,
    TimePrecision,
)
from ingestion.models import (
    CandidateMatch,
    CandidateStatus,
    CanonicalizationPlan,
    CanonicalizationPlanStatus,
)
from venues.models import Venue, VenueType

from .canonicalization_test_support import (
    canonicalize_new_candidate,
    complete_payload,
    empty_occurrence_value,
    make_candidate,
    update_description_proposal,
)

pytestmark = pytest.mark.django_db


def test_update_plan_changes_one_match_and_links_the_new_observation() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="message-1"))
    event = first.canonicalization_plan.target_event
    follow_up = complete_payload()
    follow_up.description = "A new source-grounded combined description."
    review = make_candidate(follow_up, identity="message-2")
    proposal = update_description_proposal(event.pk, follow_up.description)

    plan = canonicalize_candidate(
        review.pk,
        expected_version=review.edit_version,
        decision=proposal,
    )

    event.refresh_from_db()
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert event.description == follow_up.description
    assert EventSourceLink.objects.filter(event=event).count() == 2
    assert EventObservation.objects.filter(source_link__event=event).count() == 2
    assert EventRevision.objects.filter(event=event).count() == 2


def test_classification_add_codes_preserves_existing_codes() -> None:
    EventPurpose.objects.get(code="NETWORKING_COMMUNITY")
    EventPurpose.objects.get(code="LEARNING_RESEARCH")
    original = complete_payload()
    original.purposes = CandidateControlledValues(supported_codes=["NETWORKING_COMMUNITY"])
    first = canonicalize_new_candidate(make_candidate(original, identity="message-1"))
    event = first.canonicalization_plan.target_event
    follow_up = complete_payload()
    candidate = make_candidate(follow_up, identity="message-2")
    proposal = CanonicalizationProposal(
        action=CanonicalizationAction.UPDATE,
        target_event_id=event.pk,
        reasoning="Add a newly supported purpose without replacing the existing purpose.",
        add_event=None,
        event_changes=[],
        classification_changes=[
            CanonicalClassificationChange(
                kind=ClassificationKind.PURPOSE,
                operation=ClassificationOperation.ADD_CODES,
                codes=["LEARNING_RESEARCH"],
            )
        ],
        organizer_changes=[],
        occurrence_changes=[],
        registration_changes=[],
    )

    plan = canonicalize_candidate(
        candidate.pk,
        expected_version=candidate.edit_version,
        decision=proposal,
    )

    event.refresh_from_db()
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert set(event.purposes.values_list("code", flat=True)) == {
        "NETWORKING_COMMUNITY",
        "LEARNING_RESEARCH",
    }


def test_add_can_create_a_separate_event_even_when_matches_exist() -> None:
    canonicalize_new_candidate(make_candidate(complete_payload(), identity="message-1"))
    review = make_candidate(complete_payload(), identity="message-2")
    proposal = CanonicalizationProposal(
        action=CanonicalizationAction.ADD,
        target_event_id=None,
        reasoning="The apparent match is a separate event edition.",
        add_event=CanonicalEventCreate(
            title="Test event - separate edition",
            description="Initial event description.",
            image_reference=None,
            notes=None,
            audience_notes=None,
            formats=[],
            topics=[],
            purposes=[],
            audiences=[],
            organizers=[],
            occurrences=[],
            registrations=[],
        ),
        event_changes=[],
        classification_changes=[],
        organizer_changes=[],
        occurrence_changes=[],
        registration_changes=[],
    )

    plan = canonicalize_candidate(
        review.pk,
        expected_version=review.edit_version,
        decision=proposal,
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.application_error
    assert CandidateMatch.objects.filter(event_candidate=review).exists()
    assert Event.objects.count() == 2


def test_reconciliation_add_numbers_missing_occurrences_in_list_order() -> None:
    canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    payload = complete_payload()
    payload.occurrences += [payload.occurrences[0].model_copy(update={"local_ref": "session-2"})]
    review = make_candidate(payload, identity="follow-up")
    proposal = automatic_add_proposal(payload)
    for occurrence in proposal.add_event.occurrences:
        occurrence.sequence = None

    plan = canonicalize_candidate(
        review.pk, expected_version=review.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert CandidateMatch.objects.filter(event_candidate=review).exists()
    assert list(plan.target_event.occurrences.values_list("sequence", flat=True)) == [1, 2]
    assert [item["sequence"] for item in plan.generated_proposal["add_event"]["occurrences"]] == [
        None,
        None,
    ]


@pytest.mark.parametrize(("existing_sequence", "assigned_sequence"), [(2, 4), (32767, 0)])
def test_reconciliation_update_assigns_numbers_to_new_occurrences(
    existing_sequence, assigned_sequence
) -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    original = event.occurrences.get()
    original.sequence = existing_sequence
    original.save(update_fields=("sequence",))
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "A follow-up adds two sessions.")
    first_new = automatic_add_proposal(complete_payload()).add_event.occurrences[0]
    first_new.label = "Number assigned by backend"
    first_new.sequence = None
    second_new = first_new.model_copy(
        update={"client_ref": "additional-2", "label": "Explicit order", "sequence": 3}
    )
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.ADD, id=None, changed_fields=[], value=value
        )
        for value in (first_new, second_new)
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.application_error
    original.refresh_from_db()
    assert original.sequence == existing_sequence
    assert event.occurrences.get(label=first_new.label).sequence == assigned_sequence
    assert event.occurrences.get(label=second_new.label).sequence == 3
    assert plan.generated_proposal["occurrence_changes"][0]["value"]["sequence"] is None


def undated_session(client_ref: str, label: str):
    session = automatic_add_proposal(complete_payload()).add_event.occurrences[0]
    return session.model_copy(
        update={
            "client_ref": client_ref,
            "label": label,
            "sequence": None,
            "start_date": None,
            "start_time": None,
            "time_precision": TimePrecision.UNKNOWN,
        }
    )


def session_registration(client_ref: str) -> CanonicalRegistrationValue:
    return CanonicalRegistrationValue(
        name="Session sign-up",
        scope=RegistrationScope.OCCURRENCE,
        occurrence_id=None,
        occurrence_client_ref=client_ref,
        url="https://example.com/session-sign-up",
        opens_date=None,
        opens_time=None,
        closes_date=None,
        closes_time=None,
        instructions=None,
    )


def test_update_omits_undated_new_sessions_and_applies_the_remaining_changes() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="series")
    proposal = update_description_proposal(event.pk, "The series lists its next sessions.")
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.ADD,
            id=None,
            changed_fields=[],
            value=undated_session("nlp", "Introduction to NLP"),
        )
    ]
    proposal.registration_changes = [
        CanonicalRegistrationChange(
            operation=ObjectOperation.ADD,
            id=None,
            changed_fields=[],
            value=session_registration("nlp"),
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    event.refresh_from_db()
    assert event.description == "The series lists its next sessions."
    assert event.occurrences.count() == 1
    assert not event.registrations.exists()
    assert [(flag["code"], flag["path"]) for flag in plan.domain_flags] == [
        ("UNDATED_OCCURRENCE_OMITTED", "occurrence_changes.0"),
        ("UNDATED_OCCURRENCE_REGISTRATION_OMITTED", "registration_changes.0"),
    ]
    assert plan.domain_flags[0]["label"] == "Introduction to NLP"
    assert plan.generated_proposal["occurrence_changes"][0]["value"]["start_date"] is None
    assert plan.effective_proposal["occurrence_changes"] == []


def test_update_with_only_undated_sessions_becomes_a_flagged_link() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="series")
    proposal = update_description_proposal(event.pk, "unused")
    proposal.event_changes = []
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.ADD,
            id=None,
            changed_fields=[],
            value=undated_session("cv", "CV workshop"),
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert plan.action == CanonicalizationAction.LINK_ONLY
    assert plan.domain_flags[0]["code"] == "UNDATED_OCCURRENCE_OMITTED"
    assert event.occurrences.count() == 1
    assert EventSourceLink.objects.filter(event=event).count() == 2


def test_reconciliation_add_keeps_dated_sessions_and_flags_undated_ones() -> None:
    canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    payload = complete_payload()
    candidate = make_candidate(payload, identity="separate")
    proposal = automatic_add_proposal(payload)
    proposal.add_event.occurrences[0].sequence = None
    proposal.add_event.occurrences.append(undated_session("later", "Later session"))
    proposal.add_event.registrations = [session_registration("later")]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert list(plan.target_event.occurrences.values_list("sequence", flat=True)) == [1]
    assert not plan.target_event.registrations.exists()
    assert [flag["path"] for flag in plan.domain_flags] == [
        "add_event.occurrences.1",
        "add_event.registrations.0",
    ]


def test_automatic_add_flags_an_undated_session_and_its_registration() -> None:
    payload = complete_payload()
    payload.occurrences.append(CandidateOccurrence(local_ref="later", label="Later session"))
    payload.registrations = [
        CandidateRegistration(
            scope=RegistrationScope.OCCURRENCE, occurrence_ref="later", name="Later sign-up"
        )
    ]

    review = canonicalize_new_candidate(make_candidate(payload))

    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert plan.model_invocation is None
    assert list(plan.target_event.occurrences.values_list("sequence", flat=True)) == [1]
    assert not plan.target_event.registrations.exists()
    assert [(flag["code"], flag["path"]) for flag in plan.domain_flags] == [
        ("UNDATED_OCCURRENCE_OMITTED", "add_event.occurrences.1"),
        ("UNDATED_OCCURRENCE_REGISTRATION_OMITTED", "add_event.registrations.0"),
    ]


def test_automatic_add_keeps_description_and_notes_separate() -> None:
    payload = complete_payload()
    payload.notes = "Doors open at 18:30; enter through the back door."

    review = canonicalize_new_candidate(make_candidate(payload))

    event = review.canonicalization_plan.target_event
    assert event.description == "Initial event description."
    assert event.notes == "Doors open at 18:30; enter through the back door."


def test_update_sets_and_then_clears_notes_without_touching_the_description() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    for identity, operation, value in (
        ("notice", FieldOperation.SET, "Registration has closed."),
        ("cleared", FieldOperation.CLEAR, None),
    ):
        candidate = make_candidate(complete_payload(), identity=identity)
        proposal = update_description_proposal(event.pk, "unused")
        proposal.event_changes = [
            CanonicalEventFieldChange(field=EventField.NOTES, operation=operation, value=value)
        ]

        plan = canonicalize_candidate(
            candidate.pk, expected_version=candidate.edit_version, decision=proposal
        )

        assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
        event.refresh_from_db()
        assert event.notes == (value or "")
        assert event.description == "Initial event description."


def test_nonexistent_proposed_venue_is_flagged_without_blocking_the_event() -> None:
    payload = complete_payload()
    payload.occurrences[0].suggested_venue_ids = [999999]

    review = canonicalize_new_candidate(make_candidate(payload))

    plan = review.canonicalization_plan
    assert review.status == CandidateStatus.PROCESSED
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert plan.grounding_flags[0]["code"] == "VENUE_ID_UNSUPPORTED"
    assert plan.grounding_flags[0]["suggested_venue_ids"] == [999999]
    assert not plan.target_event.occurrences.get().venues.exists()


def test_automatic_add_omits_unsupported_classification_codes_with_a_flag() -> None:
    payload = complete_payload()
    # A purpose code placed under topics, as observed in extraction output.
    payload.topics = CandidateControlledValues(
        supported_codes=["COMPUTING_TECHNOLOGY", "CAREER_RECRUITMENT"]
    )

    review = canonicalize_new_candidate(make_candidate(payload))

    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert list(plan.target_event.topics.values_list("code", flat=True)) == ["COMPUTING_TECHNOLOGY"]
    assert plan.domain_flags == [
        {
            "code": "UNSUPPORTED_CLASSIFICATION_OMITTED",
            "path": "add_event.topics",
            "message": "Unsupported topics codes were left out of the new Event.",
            "codes": ["CAREER_RECRUITMENT"],
        }
    ]


@pytest.mark.parametrize("model_written", [False, True], ids=["automatic", "model"])
def test_new_event_leaves_out_values_it_cannot_store(model_written) -> None:
    payload = complete_payload()
    all_day, deadline = (
        payload.occurrences[0].model_copy(update=update)
        for update in (
            # A polling day that was also given its opening hours.
            {
                "start_date": date(2026, 9, 8),
                "start_time": time(0, 0),
                "end_date": date(2026, 9, 8),
                "end_time": time(23, 59),
                "is_all_day": True,
                "time_precision": TimePrecision.EXACT,
                "meeting_url": "not a link",
            },
            # A nomination period that names only its closing time.
            {
                "local_ref": "nominations",
                "start_date": date(2026, 8, 30),
                "start_time": None,
                "end_date": date(2026, 9, 2),
                "end_time": time(23, 59),
                "is_all_day": False,
                "time_precision": TimePrecision.UNKNOWN,
            },
        )
    )
    payload.occurrences = [all_day, deadline]
    payload.audiences = CandidateControlledValues(supported_codes=["Hall XI residents"])
    if model_written:
        canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    candidate = make_candidate(payload, identity="separate")
    proposal = automatic_add_proposal(payload)

    plan = canonicalize_candidate(
        candidate.pk,
        expected_version=candidate.edit_version,
        decision=proposal if model_written else None,
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert CandidateMatch.objects.filter(event_candidate=candidate).exists() is model_written
    polling, nominations = plan.target_event.occurrences.order_by("sequence")
    assert (polling.is_all_day, polling.start_time, polling.end_time) == (True, None, None)
    assert polling.start_date == polling.end_date == date(2026, 9, 8)
    assert not polling.meeting_url
    assert (nominations.start_date, nominations.end_date) == (date(2026, 8, 30), date(2026, 9, 2))
    assert nominations.end_time is None
    assert not plan.target_event.audiences.exists()
    assert [(flag["path"], flag["codes"]) for flag in plan.domain_flags] == [
        ("add_event.audiences", ["Hall XI residents"])
    ]
    # The model's original answer stays available for review.
    generated = plan.generated_proposal["add_event"]
    assert generated["occurrences"][0]["end_time"] == "23:59:00"
    assert generated["audiences"] == ["Hall XI residents"]


def all_day_event():
    payload = complete_payload()
    payload.occurrences[0].is_all_day = True
    first = canonicalize_new_candidate(make_candidate(payload, identity="first"))
    return first.canonicalization_plan.target_event


def times_change(occurrence_id: int, *extra_fields, **values) -> CanonicalOccurrenceChange:
    return CanonicalOccurrenceChange(
        operation=ObjectOperation.UPDATE,
        id=occurrence_id,
        changed_fields=[
            OccurrenceField.START_TIME,
            OccurrenceField.TIME_PRECISION,
            *extra_fields,
        ],
        value=empty_occurrence_value(
            start_time=time(9, 0), time_precision=TimePrecision.EXACT, **values
        ),
    )


def test_update_ignores_times_for_an_all_day_session_and_applies_the_rest() -> None:
    event = all_day_event()
    occurrence = event.occurrences.get()
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "Polling has begun.")
    added = automatic_add_proposal(complete_payload()).add_event.occurrences[0]
    proposal.occurrence_changes = [
        times_change(occurrence.pk, OccurrenceField.LABEL, label="Polling"),
        CanonicalOccurrenceChange(
            operation=ObjectOperation.ADD,
            id=None,
            changed_fields=[],
            value=added.model_copy(
                update={
                    "client_ref": "second-day",
                    "label": "Second day",
                    "sequence": None,
                    "start_time": time(9, 0),
                    "is_all_day": True,
                }
            ),
        ),
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    event.refresh_from_db()
    occurrence.refresh_from_db()
    assert event.description == "Polling has begun."
    assert (occurrence.label, occurrence.is_all_day, occurrence.start_time) == (
        "Polling",
        True,
        None,
    )
    second_day = event.occurrences.get(label="Second day")
    assert (second_day.is_all_day, second_day.start_time) == (True, None)


def test_update_with_only_all_day_times_becomes_a_link() -> None:
    event = all_day_event()
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "unused")
    proposal.event_changes = []
    proposal.occurrence_changes = [times_change(event.occurrences.get().pk)]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert plan.action == CanonicalizationAction.LINK_ONLY


def test_update_can_turn_an_all_day_session_into_a_timed_one() -> None:
    event = all_day_event()
    occurrence = event.occurrences.get()
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "The session now has a start time.")
    proposal.occurrence_changes = [
        times_change(occurrence.pk, OccurrenceField.IS_ALL_DAY, is_all_day=False)
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    occurrence.refresh_from_db()
    assert (occurrence.is_all_day, occurrence.start_time) == (False, time(9, 0))
    assert plan.domain_flags == []


def test_unsupported_classification_in_an_update_rejects_the_plan() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "A new description.")
    proposal.classification_changes = [
        CanonicalClassificationChange(
            kind=ClassificationKind.FORMAT,
            operation=ClassificationOperation.ADD_CODES,
            codes=["NOT_SUPPORTED"],
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.REJECTED
    assert any(
        issue["code"] == "UNSUPPORTED_CLASSIFICATION_CODE" for issue in plan.validation_issues
    )
    event.refresh_from_db()
    assert event.description == "Initial event description."


def test_stale_update_does_not_overwrite_a_changed_event() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="message-1"))
    event = first.canonicalization_plan.target_event
    review = make_candidate(complete_payload(), identity="message-2")
    plan = canonicalize_candidate(
        review.pk,
        expected_version=review.edit_version,
        decision=update_description_proposal(event.pk, "Proposed description"),
        apply_ready=False,
    )
    event.description = "Manual concurrent edit"
    event.save()

    result = apply_canonicalization_plan(plan.pk, expected_version=plan.plan_version)

    event.refresh_from_db()
    plan.refresh_from_db()
    assert result.status == CanonicalizationPlanStatus.STALE
    assert plan.status == CanonicalizationPlanStatus.STALE
    assert event.description == "Manual concurrent edit"


def test_occurrence_update_explicitly_clears_venue_and_sets_tba_text() -> None:
    venue = Venue.objects.create(
        name="North Spine",
        normalized_name="north spine",
        venue_type=VenueType.OTHER,
        is_verified=True,
    )
    payload = complete_payload()
    payload.occurrences[0].attendance_mode = AttendanceMode.IN_PERSON
    payload.occurrences[0].raw_location = "North Spine"
    payload.occurrences[0].meeting_url = None
    payload.occurrences[0].suggested_venue_ids = [venue.pk]
    first = canonicalize_new_candidate(make_candidate(payload, identity="message-1"))
    event = first.canonicalization_plan.target_event
    occurrence = event.occurrences.get()
    review = make_candidate(payload, identity="message-2")
    proposal = CanonicalizationProposal(
        action=CanonicalizationAction.UPDATE,
        target_event_id=event.pk,
        reasoning="The follow-up replaces the known venue with TBA.",
        add_event=None,
        event_changes=[],
        classification_changes=[],
        organizer_changes=[],
        occurrence_changes=[
            CanonicalOccurrenceChange(
                operation=ObjectOperation.UPDATE,
                id=occurrence.pk,
                changed_fields=[OccurrenceField.RAW_LOCATION_TEXT, OccurrenceField.VENUE_IDS],
                value=empty_occurrence_value(raw_location_text="TBA", venue_ids=[]),
            )
        ],
        registration_changes=[],
    )

    plan = canonicalize_candidate(
        review.pk,
        expected_version=review.edit_version,
        decision=proposal,
    )

    occurrence.refresh_from_db()
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.application_error
    assert occurrence.raw_location_text == "TBA"
    assert occurrence.venues.count() == 0


def test_reapplying_an_applied_plan_is_idempotent() -> None:
    review = canonicalize_new_candidate(make_candidate(complete_payload()))
    plan = CanonicalizationPlan.objects.get(event_candidate=review)

    apply_canonicalization_plan(plan.pk, expected_version=plan.plan_version)

    assert Event.objects.count() == 1
    assert EventObservation.objects.count() == 1
    assert EventRevision.objects.count() == 1
