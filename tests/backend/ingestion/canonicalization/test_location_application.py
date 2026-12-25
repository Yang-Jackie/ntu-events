import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from events.models import PublicationStatus
from ingestion.canonicalization.application.service import apply_canonicalization_plan
from ingestion.canonicalization.plans.validation.references import validate_venue_ids
from ingestion.canonicalization.workflow import (
    canonicalize_candidate,
    process_candidate,
    update_canonicalization_plan,
)
from ingestion.contracts import (
    AttendanceMode,
    CanonicalOccurrenceChange,
    ObjectOperation,
    OccurrenceField,
)
from ingestion.models import CanonicalizationPlanStatus
from ingestion.raw_storage import LocalRawContentStorage
from venues.models import Venue

from tests.backend.ingestion.canonicalization.canonicalization_test_support import (
    complete_payload,
    empty_occurrence_value,
    make_candidate,
    update_description_proposal,
)

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("raw", "suggested_codes", "expected", "flag_code"),
    [
        ("Hall Eleven reading lounge", ["HALL11"], ["HALL11"], "VENUE_LABEL_NOT_FOUND"),
        ("Hall 11 Reading Room", [], [], "VENUE_ID_MISSING"),
        (
            "Hall 11 in the morning, LT2A after lunch, then the unnamed pavilion",
            ["HALL11", "invalid", "NS_LT2A"],
            ["HALL11", "NS_LT2A"],
            "VENUE_ID_UNSUPPORTED",
        ),
        ("Hall 11 Reading Room", ["HALL11"], ["HALL11"], None),
    ],
)
def test_automatic_add_keeps_eligible_venue_ids_and_raw_location(
    raw, suggested_codes, expected, flag_code
):
    payload = complete_payload()
    payload.occurrences[0].attendance_mode = AttendanceMode.IN_PERSON
    payload.occurrences[0].meeting_url = None
    payload.occurrences[0].raw_location = raw
    ids = [
        Venue.objects.get(code=code).pk if code != "invalid" else 999999 for code in suggested_codes
    ]
    payload.occurrences[0].suggested_venue_ids = ids
    candidate = make_candidate(payload)
    original = candidate.extracted_payload
    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, raw_document={"text": raw}
    )
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence = plan.target_event.occurrences.get()
    assert list(occurrence.occurrencevenue_set.values_list("venue__code", flat=True)) == expected
    assert occurrence.raw_location_text == raw
    candidate.refresh_from_db()
    assert candidate.extracted_payload == candidate.effective_payload == original
    assert plan.generated_proposal["add_event"]["occurrences"][0]["venue_ids"] == ids
    assert [flag["code"] for flag in plan.grounding_flags] == ([flag_code] if flag_code else [])


@pytest.mark.parametrize(
    ("source_text", "expected_codes"),
    [
        ("Meet at Lecture Theatre 17 (North Spine).", ["VENUE_LABEL_NOT_FOUND"]),
        ("Meet at Lecture Theatre 70.", ["VENUE_LABEL_NOT_FOUND"]),
        ("Meet at Lecture Theatre 7.", []),
        ("Meet at NS1-02-03.", []),
    ],
)
def test_venue_grounding_checks_the_linked_venues_labels_independently_of_the_raw_location(
    source_text, expected_codes
):
    lt7 = Venue.objects.get(code="NS_LT7")
    payload = complete_payload()
    occurrence = payload.occurrences[0]
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.raw_location = "Lecture Theatre 17 (North Spine)"
    occurrence.suggested_venue_ids = [lt7.pk]
    occurrence.venue_source_excerpt = source_text
    candidate = make_candidate(payload)

    plan = canonicalize_candidate(
        candidate.pk,
        expected_version=candidate.edit_version,
        raw_document={"text": source_text},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence = plan.target_event.occurrences.get()
    assert occurrence.venues.get() == lt7
    assert occurrence.raw_location_text == "Lecture Theatre 17 (North Spine)"
    assert [flag["code"] for flag in plan.grounding_flags] == expected_codes
    if expected_codes:
        assert plan.grounding_flags[0]["venue_ids"] == [lt7.pk]


def test_no_match_worker_loads_saved_venue_quote_without_calling_model(tmp_path):
    payload = complete_payload()
    occurrence = payload.occurrences[0]
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.raw_location = "Hall Eleven reading lounge"
    occurrence.suggested_venue_ids = [Venue.objects.get(code="HALL11").pk]
    occurrence.venue_source_excerpt = "We'll meet in Hall 11's reading lounge."
    candidate = make_candidate(payload)
    storage = LocalRawContentStorage(tmp_path)
    saved = storage.save(
        json.dumps({"text": occurrence.venue_source_excerpt}).encode(), suffix=".json"
    )
    document = candidate.extraction_run.raw_source_document
    document.storage_key = saved.storage_key
    document.save(update_fields=("storage_key",))
    provider = Mock()

    plan = process_candidate(candidate_id=candidate.pk, decision_provider=provider, storage=storage)

    provider.decide.assert_not_called()
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert plan.grounding_flags == []
    assert plan.target_event.occurrences.get().venues.get().code == "HALL11"


def test_automatic_add_drops_an_unreviewed_venue_and_keeps_raw_location():
    hall = Venue.objects.get(code="HALL11")
    hall.is_verified = False
    hall.save(update_fields=("is_verified",))
    payload = complete_payload()
    occurrence = payload.occurrences[0]
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.raw_location = "Hall 11"
    occurrence.suggested_venue_ids = [hall.pk]
    candidate = make_candidate(payload)

    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, raw_document={"text": "Hall 11"}
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence = plan.target_event.occurrences.get()
    assert occurrence.raw_location_text == "Hall 11"
    assert not occurrence.venues.exists()
    assert [flag["code"] for flag in plan.grounding_flags] == ["VENUE_ID_UNSUPPORTED"]


def test_description_update_preserves_the_owners_existing_location():
    candidate = make_candidate(complete_payload())
    first = canonicalize_candidate(candidate.pk, expected_version=candidate.edit_version)
    event = first.target_event
    occurrence = event.occurrences.get()
    occurrence.raw_location_text = "Owner-reviewed reading room"
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.save()
    occurrence.venues.add(Venue.objects.get(code="HALL11"))
    next_candidate = make_candidate(complete_payload(), identity="follow-up")
    plan = canonicalize_candidate(
        next_candidate.pk,
        expected_version=next_candidate.edit_version,
        decision=update_description_proposal(event.pk, "Updated description"),
    )
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence.refresh_from_db()
    assert occurrence.raw_location_text == "Owner-reviewed reading room"
    assert list(occurrence.venues.values_list("code", flat=True)) == ["HALL11"]


def test_owner_can_repair_an_unapplied_plan_without_automatic_remapping():
    payload = complete_payload()
    payload.occurrences[0].attendance_mode = AttendanceMode.IN_PERSON
    payload.occurrences[0].raw_location = "Reading Room (RR)"
    candidate = make_candidate(payload)
    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, apply_ready=False
    )
    repaired = plan.effective_proposal
    repaired["add_event"]["occurrences"][0]["venue_ids"] = [Venue.objects.get(code="HALL11").pk]
    plan = update_canonicalization_plan(
        plan.pk, expected_version=plan.plan_version, effective_proposal=repaired
    )
    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert list(plan.target_event.occurrences.get().venues.values_list("code", flat=True)) == [
        "HALL11"
    ]


def test_application_rejects_places_removed_from_the_reviewed_registry():
    venue = Venue.objects.get(code="HALL11")
    venue.building.is_active = False
    venue.building.save(update_fields=["is_active"])
    issues = []
    validate_venue_ids([venue.pk], issues)
    assert [issue["code"] for issue in issues] == ["VENUE_NOT_REVIEWED"]


def test_reviewed_source_inventory_preserves_each_location_without_guessing():
    fixture = Path(__file__).resolve().parents[4] / "fixtures/sources/telegram/locations.json"
    cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]
    for index, case in enumerate(cases):
        payload = complete_payload()
        payload.source_url = case["source_url"]
        occurrence = payload.occurrences[0]
        occurrence.attendance_mode = AttendanceMode.IN_PERSON
        occurrence.meeting_url = None
        occurrence.raw_location = case["location"]
        occurrence.suggested_venue_ids = list(
            Venue.objects.filter(code__in=case["expected_codes"]).values_list("pk", flat=True)
        )
        candidate = make_candidate(payload, identity=f"location-case-{index}")
        plan = canonicalize_candidate(
            candidate.pk, expected_version=candidate.edit_version, precomputed_matches=[]
        )
        assert plan.status == CanonicalizationPlanStatus.APPLIED, case["location"]
        canonical = plan.target_event.occurrences.get()
        assert canonical.raw_location_text == case["location"]
        assert set(canonical.venues.values_list("code", flat=True)) == set(
            case["expected_codes"]
        ), case["location"]


@pytest.mark.parametrize(
    ("publication_status", "publish_before_application"),
    [
        (PublicationStatus.DRAFT, False),
        (PublicationStatus.PUBLISHED, False),
        (PublicationStatus.DRAFT, True),
    ],
)
def test_location_update_keeps_the_models_venue_whether_or_not_the_event_is_published(
    publication_status,
    publish_before_application,
):
    hall = Venue.objects.get(code="HALL11")
    candidate = make_candidate(complete_payload())
    plan = canonicalize_candidate(candidate.pk, expected_version=candidate.edit_version)
    event = plan.target_event
    event.publication_status = publication_status
    event.save(update_fields=("publication_status",))
    occurrence = event.occurrences.get()
    occurrence.raw_location_text = "Hall 11"
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.save()
    occurrence.venues.add(hall)
    follow_up = make_candidate(complete_payload(), identity="venue-change")
    proposal = update_description_proposal(event.pk, "Venue moved.")
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.UPDATE,
            id=occurrence.pk,
            changed_fields=[OccurrenceField.RAW_LOCATION_TEXT, OccurrenceField.VENUE_IDS],
            value=empty_occurrence_value(
                raw_location_text="Hall Eleven reading lounge",
                venue_ids=[hall.pk],
                venue_source_excerpt="A quote that the model got wrong.",
            ),
        )
    ]

    plan = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": "Head to the reading lounge at Hall Eleven."},
        apply_ready=not publish_before_application,
    )

    if publish_before_application:
        assert plan.status == CanonicalizationPlanStatus.READY
        event.publication_status = PublicationStatus.PUBLISHED
        event.save(update_fields=("publication_status",))
        result = apply_canonicalization_plan(plan.pk, expected_version=plan.plan_version)
        assert result.status == CanonicalizationPlanStatus.STALE
        occurrence.refresh_from_db()
        assert occurrence.raw_location_text == "Hall 11"
        return

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence.refresh_from_db()
    assert occurrence.raw_location_text == "Hall Eleven reading lounge"
    assert list(occurrence.venues.all()) == [hall]
    assert [
        flag["code"]
        for flag in plan.grounding_flags
        if flag["path"].startswith("occurrence_changes.")
    ] == ["VENUE_LABEL_NOT_FOUND", "SOURCE_EXCERPT_UNVERIFIED"]


@pytest.mark.parametrize(
    ("wording", "source_text", "answer_codes", "expected_codes", "expected_flags"),
    [
        (
            "TR102 at south spine level 1",
            "TR102 is at south spine level 1.",
            ["FBS_CENTRAL_SOUTH_SPINE_TR102"],
            ["FBS_CENTRAL_SOUTH_SPINE_TR102"],
            [],
        ),
        ("Marina Bay Sands", "Moved to Marina Bay Sands.", None, [], ["VENUE_ID_MISSING"]),
        ("Marina Bay Sands", "Moved to Marina Bay Sands.", [], [], ["VENUE_ID_MISSING"]),
        ("Hall 11", "Moved to Hall 11.", ["HALL11"], ["HALL11"], []),
        (
            "Marina Bay Sands",
            "Moved to Marina Bay Sands.",
            ["FBS_CENTRAL_SOUTH_SPINE_TR102"],
            ["FBS_CENTRAL_SOUTH_SPINE_TR102"],
            ["VENUE_LABEL_NOT_FOUND"],
        ),
    ],
)
def test_new_location_wording_applies_the_models_venue_when_it_is_not_listed_as_changed(
    wording, source_text, answer_codes, expected_codes, expected_flags
):
    candidate = make_candidate(complete_payload())
    plan = canonicalize_candidate(candidate.pk, expected_version=candidate.edit_version)
    event = plan.target_event
    occurrence = event.occurrences.get()
    occurrence.raw_location_text = "NTU TR102"
    occurrence.attendance_mode = AttendanceMode.IN_PERSON
    occurrence.save()
    occurrence.venues.add(Venue.objects.get(code="FBS_CENTRAL_SOUTH_SPINE_TR102"))
    proposal = update_description_proposal(event.pk, "Updated description")
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.UPDATE,
            id=occurrence.pk,
            changed_fields=[OccurrenceField.RAW_LOCATION_TEXT],
            value=empty_occurrence_value(
                raw_location_text=wording,
                venue_ids=None
                if answer_codes is None
                else [Venue.objects.get(code=code).pk for code in answer_codes],
                venue_source_excerpt=source_text,
            ),
        )
    ]
    follow_up = make_candidate(complete_payload(), identity="location-wording")

    plan = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": source_text},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    occurrence.refresh_from_db()
    assert occurrence.raw_location_text == wording
    assert list(occurrence.venues.values_list("code", flat=True)) == expected_codes
    assert [
        flag["code"]
        for flag in plan.grounding_flags
        if flag["path"].startswith("occurrence_changes.")
    ] == expected_flags
