from datetime import date, time

import pytest
from events.models import (
    Event,
    EventObservation,
    EventRevision,
    EventSourceLink,
)
from ingestion.canonicalization.application.service import apply_canonicalization_plan
from ingestion.canonicalization.decisions.projection import automatic_add_proposal
from ingestion.canonicalization.workflow import (
    canonicalize_candidate,
    update_canonicalization_plan,
)
from ingestion.contracts import (
    AttendanceMode,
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
    RegistrationField,
    RegistrationScope,
    RegistrationStatus,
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
    original = complete_payload()
    original.categories = ["COMMUNITY"]
    first = canonicalize_new_candidate(make_candidate(original, identity="message-1"))
    event = first.canonicalization_plan.target_event
    follow_up = complete_payload()
    candidate = make_candidate(follow_up, identity="message-2")
    proposal = CanonicalizationProposal(
        action=CanonicalizationAction.UPDATE,
        target_event_id=event.pk,
        reasoning="Add a newly supported category without replacing the existing one.",
        add_event=None,
        event_changes=[],
        classification_changes=[
            CanonicalClassificationChange(
                kind=ClassificationKind.CATEGORY,
                operation=ClassificationOperation.ADD_CODES,
                codes=["LEARN"],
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
    assert set(event.categories.values_list("code", flat=True)) == {"COMMUNITY", "LEARN"}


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
            notes=None,
            audience_notes=None,
            price=None,
            categories=[],
            topics=[],
            perks=[],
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
        status=RegistrationStatus.UNKNOWN,
    )


def test_update_omits_an_undated_new_session_but_keeps_its_sign_up() -> None:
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
    assert event.registrations.get().url == "https://example.com/session-sign-up"
    assert [(flag["code"], flag["path"]) for flag in plan.domain_flags] == [
        ("UNDATED_OCCURRENCE_OMITTED", "occurrence_changes.0"),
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
    assert plan.target_event.registrations.get().name == "Session sign-up"
    assert [flag["path"] for flag in plan.domain_flags] == ["add_event.occurrences.1"]


@pytest.mark.parametrize("dated_sessions", [0, 1])
def test_automatic_add_keeps_the_sign_up_of_an_undated_session(dated_sessions) -> None:
    payload = complete_payload()
    payload.occurrences = payload.occurrences[:dated_sessions]
    payload.occurrences.append(CandidateOccurrence(local_ref="later", label="Later session"))
    payload.registrations = [
        CandidateRegistration(
            scope=RegistrationScope.OCCURRENCE,
            occurrence_ref="later",
            name="Later sign-up",
            url="https://example.com/later",
        )
    ]

    review = canonicalize_new_candidate(make_candidate(payload))

    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert plan.model_invocation is None
    assert plan.target_event.occurrences.count() == dated_sessions
    registration = plan.target_event.registrations.get()
    assert (registration.name, registration.url) == ("Later sign-up", "https://example.com/later")
    assert [(flag["code"], flag["path"]) for flag in plan.domain_flags] == [
        ("UNDATED_OCCURRENCE_OMITTED", f"add_event.occurrences.{dated_sessions}"),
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
    # A category code placed under topics.
    payload.topics = ["COMPUTING_TECHNOLOGY", "CAREER"]

    review = canonicalize_new_candidate(make_candidate(payload))

    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert list(plan.target_event.topics.values_list("code", flat=True)) == ["COMPUTING_TECHNOLOGY"]
    assert plan.domain_flags == [
        {
            "code": "UNSUPPORTED_CLASSIFICATION_OMITTED",
            "path": "add_event.topics",
            "message": "Unsupported topics codes were left out.",
            "codes": ["CAREER"],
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
    payload.perks = ["Free bubble tea"]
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
    assert not plan.target_event.perks.exists()
    assert [(flag["path"], flag["codes"]) for flag in plan.domain_flags] == [
        ("add_event.perks", ["Free bubble tea"])
    ]
    # The model's original answer stays available for review.
    generated = plan.generated_proposal["add_event"]
    assert generated["occurrences"][0]["end_time"] == "23:59:00"
    assert generated["perks"] == ["Free bubble tea"]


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


@pytest.mark.parametrize(
    ("operation", "codes", "expected"),
    [
        (
            "ADD_CODES",
            ["BUSINESS_FINANCE", "SUSTAINABILITY"],
            {"COMPUTING_TECHNOLOGY", "BUSINESS_FINANCE"},
        ),
        ("ADD_CODES", ["SUSTAINABILITY"], {"COMPUTING_TECHNOLOGY"}),
        ("REMOVE_CODES", ["SUSTAINABILITY"], {"COMPUTING_TECHNOLOGY"}),
        ("REPLACE_CODES", ["BUSINESS_FINANCE", "SUSTAINABILITY"], {"BUSINESS_FINANCE"}),
        # Must not be read as an empty replacement, which clears every topic.
        ("REPLACE_CODES", ["SUSTAINABILITY"], {"COMPUTING_TECHNOLOGY"}),
    ],
)
def test_update_leaves_out_unsupported_labels_and_applies_the_rest(
    operation, codes, expected
) -> None:
    payload = complete_payload()
    payload.topics = ["COMPUTING_TECHNOLOGY"]
    first = canonicalize_new_candidate(make_candidate(payload, identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "A new description.")
    proposal.classification_changes = [
        CanonicalClassificationChange(
            kind=ClassificationKind.TOPIC,
            operation=ClassificationOperation(operation),
            codes=codes,
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    event.refresh_from_db()
    assert event.description == "A new description."
    assert set(event.topics.values_list("code", flat=True)) == expected
    assert plan.domain_flags == [
        {
            "code": "UNSUPPORTED_CLASSIFICATION_OMITTED",
            "path": "classification_changes",
            "message": "Unsupported topics codes were left out.",
            "codes": ["SUSTAINABILITY"],
        }
    ]
    # The model's answer stays available for review.
    assert plan.generated_proposal["classification_changes"][0]["codes"] == codes


def test_update_with_only_unsupported_labels_links_the_post_without_changes() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "unused")
    proposal.event_changes = []
    proposal.classification_changes = [
        CanonicalClassificationChange(
            kind=ClassificationKind.TOPIC,
            operation=ClassificationOperation.ADD_CODES,
            codes=["SUSTAINABILITY"],
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    assert plan.action == CanonicalizationAction.LINK_ONLY
    assert plan.target_event == event
    assert EventObservation.objects.filter(source_link__event=event).count() == 2


def test_owner_repair_with_an_unsupported_label_is_rejected() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="first"))
    event = first.canonicalization_plan.target_event
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "A new description.")
    # An unknown session keeps the plan rejected, so that it can be repaired.
    proposal.occurrence_changes = [times_change(999999, OccurrenceField.IS_ALL_DAY)]
    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )
    assert plan.status == CanonicalizationPlanStatus.REJECTED
    proposal.occurrence_changes = []
    proposal.classification_changes = [
        CanonicalClassificationChange(
            kind=ClassificationKind.TOPIC,
            operation=ClassificationOperation.ADD_CODES,
            codes=["SUSTAINABILITY"],
        )
    ]

    plan = update_canonicalization_plan(
        plan.pk,
        expected_version=plan.plan_version,
        effective_proposal=proposal.model_dump(mode="json"),
    )

    assert plan.status == CanonicalizationPlanStatus.REJECTED
    assert [issue["code"] for issue in plan.validation_issues] == [
        "UNSUPPORTED_CLASSIFICATION_CODE"
    ]
    event.refresh_from_db()
    assert event.description == "Initial event description."


def recruitment_event():
    payload = complete_payload()
    payload.occurrences = []
    payload.audience_notes = "Hall XI residents"
    payload.price = "$5"
    payload.categories = ["APPLY_JOIN", "COMMUNITY"]
    payload.topics = ["COMPUTING_TECHNOLOGY"]
    payload.perks = ["FREE_FOOD"]
    payload.registrations = [
        CandidateRegistration(
            scope=RegistrationScope.EVENT,
            name="Apply",
            url="https://example.com/apply",
            closes_date=date(2026, 9, 27),
            closes_time=time(23, 59),
        ),
        CandidateRegistration(scope=RegistrationScope.EVENT, status=RegistrationStatus.FULL),
    ]
    review = canonicalize_new_candidate(make_candidate(payload, identity="recruitment"))
    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    return plan.target_event


def test_new_event_keeps_opportunity_details_from_the_candidate() -> None:
    event = recruitment_event()

    assert (event.audience_notes, event.price) == ("Hall XI residents", "$5")
    assert set(event.categories.values_list("code", flat=True)) == {"APPLY_JOIN", "COMMUNITY"}
    assert list(event.topics.values_list("code", flat=True)) == ["COMPUTING_TECHNOLOGY"]
    assert list(event.perks.values_list("code", flat=True)) == ["FREE_FOOD"]
    # A sign-up known only by its status is kept.
    assert set(event.registrations.values_list("name", "status")) == {
        ("Apply", "UNKNOWN"),
        ("Registration", "FULL"),
    }
    snapshot = event.revisions.get().after_snapshot
    assert (snapshot["price"], snapshot["perks"]) == ("$5", ["FREE_FOOD"])


def test_update_changes_price_audience_perks_and_registration_status() -> None:
    event = recruitment_event()
    registration = event.registrations.get(name="Apply")
    candidate = make_candidate(complete_payload(), identity="follow-up")
    proposal = update_description_proposal(event.pk, "unused")
    proposal.event_changes = [
        CanonicalEventFieldChange(
            field=EventField.AUDIENCE_NOTES, operation=FieldOperation.CLEAR, value=None
        ),
        CanonicalEventFieldChange(
            field=EventField.PRICE, operation=FieldOperation.SET, value="Free"
        ),
    ]
    proposal.classification_changes = [
        CanonicalClassificationChange(
            kind=ClassificationKind.PERK,
            operation=ClassificationOperation.REPLACE_CODES,
            codes=["PRIZES"],
        )
    ]
    # The deadline is withdrawn and sign-ups close early; everything else stays.
    value = session_registration("unused").model_copy(
        update={
            "scope": RegistrationScope.EVENT,
            "occurrence_client_ref": None,
            "status": RegistrationStatus.CLOSED,
        }
    )
    proposal.registration_changes = [
        CanonicalRegistrationChange(
            operation=ObjectOperation.UPDATE,
            id=registration.pk,
            changed_fields=[
                RegistrationField.STATUS,
                RegistrationField.CLOSES_DATE,
                RegistrationField.CLOSES_TIME,
            ],
            value=value,
        )
    ]

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    event.refresh_from_db()
    registration.refresh_from_db()
    assert (event.audience_notes, event.price) == ("", "Free")
    assert list(event.perks.values_list("code", flat=True)) == ["PRIZES"]
    assert (registration.status, registration.closes_date, registration.closes_time) == (
        "CLOSED",
        None,
        None,
    )
    assert registration.url == "https://example.com/apply"


def test_links_without_a_scheme_are_stored_so_that_a_browser_can_open_them() -> None:
    payload = complete_payload()
    payload.occurrences[0].meeting_url = "meet.example.com/new"
    payload.registrations = [
        CandidateRegistration(
            scope=RegistrationScope.EVENT, name="Register", url="example.com/register"
        )
    ]
    review = canonicalize_new_candidate(make_candidate(payload, identity="bare-links"))
    event = review.canonicalization_plan.target_event
    occurrence, registration = event.occurrences.get(), event.registrations.get()
    assert occurrence.meeting_url == "https://meet.example.com/new"
    assert registration.url == "https://example.com/register"

    candidate = make_candidate(payload, identity="follow-up")
    proposal = update_description_proposal(event.pk, "unused")
    proposal.event_changes = []
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.UPDATE,
            id=occurrence.pk,
            changed_fields=[OccurrenceField.MEETING_URL],
            value=empty_occurrence_value(meeting_url="meet.example.com/moved"),
        )
    ]
    proposal.registration_changes = [
        CanonicalRegistrationChange(
            operation=ObjectOperation.UPDATE,
            id=registration.pk,
            changed_fields=[RegistrationField.URL],
            # The whole-event sign-up also names a session, which is ignored.
            value=session_registration("unused").model_copy(
                update={"scope": RegistrationScope.EVENT, "url": "www.example.com/new"}
            ),
        )
    ]
    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, decision=proposal
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED, plan.validation_issues
    occurrence.refresh_from_db()
    registration.refresh_from_db()
    assert occurrence.meeting_url == "https://meet.example.com/moved"
    assert registration.url == "https://www.example.com/new"
    assert registration.event == event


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
