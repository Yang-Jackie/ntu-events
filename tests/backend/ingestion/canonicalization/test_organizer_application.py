import pytest
from events.api.serializers import OrganizerSerializer
from events.models import PublicationStatus
from ingestion.canonicalization.workflow import canonicalize_candidate
from ingestion.contracts import (
    CandidateOrganizer,
    CanonicalOrganizerChange,
    CanonicalOrganizerValue,
    ObjectOperation,
    OrganizerField,
)
from ingestion.models import CanonicalizationPlanStatus
from organizers.models import Organizer

from tests.backend.ingestion.canonicalization.canonicalization_test_support import (
    complete_payload,
    make_candidate,
    update_description_proposal,
)

pytestmark = pytest.mark.django_db


def test_add_keeps_contextual_id_and_raw_fallbacks():
    mlda = Organizer.objects.get(catalog_code="machine-learning-and-data-analytics-laboratory")
    payload = complete_payload()
    excerpt = (
        "Hosted by MLDA @ EEE, with applications handled by Makers Circle and Design Collective."
    )
    payload.organizers = [
        CandidateOrganizer(
            name="MLDA @ EEE", suggested_organizer_id=mlda.pk, source_excerpt=excerpt
        ),
        CandidateOrganizer(
            name="Makers Circle",
            role="Team application coordinator",
            suggested_organizer_id=999999,
            source_excerpt=excerpt,
        ),
        CandidateOrganizer(name="Design Collective", source_excerpt=excerpt),
    ]
    candidate = make_candidate(payload)
    plan = canonicalize_candidate(
        candidate.pk, expected_version=candidate.edit_version, raw_document={"text": excerpt}
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    rows = plan.target_event.eventorganizer_set.all()
    assert list(rows.values_list("raw_name", "organizer_id")) == [
        ("MLDA @ EEE", mlda.pk),
        ("Makers Circle", None),
        ("Design Collective", None),
    ]
    assert [
        (row["id"], row["name"], row["role"]) for row in OrganizerSerializer(rows, many=True).data
    ] == [
        (mlda.pk, mlda.name, ""),
        (None, "Makers Circle", "Team application coordinator"),
        (None, "Design Collective", ""),
    ]
    assert {flag["code"] for flag in plan.grounding_flags} == {
        "ORGANIZER_ID_MISSING",
        "ORGANIZER_ID_UNSUPPORTED",
    }


def test_add_keeps_model_attribution_to_the_registered_source_without_a_raw_name():
    robotics = Organizer.objects.create(name="Robotics Club", normalized_name="robotics club")
    payload = complete_payload()
    excerpt = "Join us for our workshop."
    payload.organizers = [
        CandidateOrganizer(suggested_organizer_id=robotics.pk, source_excerpt=excerpt)
    ]
    candidate = make_candidate(payload)
    source = candidate.source_representation.source
    source.organization = robotics
    source.save(update_fields=["organization"])
    plan = canonicalize_candidate(
        candidate.pk,
        expected_version=candidate.edit_version,
        raw_document={"text": excerpt, "forwarded_from": None},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert list(plan.target_event.organizers.all()) == [robotics]
    assert plan.grounding_flags == []


@pytest.mark.parametrize(
    ("operation", "source_text", "excerpt", "expected", "expected_flags"),
    [
        (
            ObjectOperation.REMOVE,
            "Clarification for the groups listed yesterday: the first club has stepped back.",
            "the first club has stepped back",
            [],
            [],
        ),
        (
            ObjectOperation.REMOVE,
            "The workshop starts later.",
            None,
            [],
            ["SOURCE_EXCERPT_MISSING"],
        ),
        (
            ObjectOperation.REMOVE,
            "We have more news soon.",
            "Robotics Club is stepping down.",
            [],
            ["SOURCE_EXCERPT_UNVERIFIED"],
        ),
        (
            ObjectOperation.UPDATE,
            "Makers Circle replaces Robotics Club as host.",
            "Makers Circle replaces Robotics Club as host.",
            [("Makers Circle", False)],
            ["ORGANIZER_ID_UNSUPPORTED"],
        ),
    ],
)
def test_reconciliation_applies_the_models_organizer_change_and_flags_grounding(
    operation, source_text, excerpt, expected, expected_flags
):
    robotics = Organizer.objects.create(name="Robotics Club", normalized_name="robotics club")
    first = make_candidate(complete_payload())
    plan = canonicalize_candidate(first.pk, expected_version=first.edit_version)
    event = plan.target_event
    outgoing = event.eventorganizer_set.create(organizer=robotics, raw_name="Robotics Club")
    follow_up = make_candidate(complete_payload(), identity="correction")
    proposal = update_description_proposal(event.pk, "Updated announcement.")
    value = None
    fields = []
    if operation == ObjectOperation.UPDATE:
        value = CanonicalOrganizerValue(
            organizer_id=999999,
            raw_name="Makers Circle",
            source_excerpt=excerpt,
            position=0,
            is_primary=False,
            role="host",
        )
        fields = [OrganizerField.ORGANIZER_ID, OrganizerField.RAW_NAME]
    proposal.organizer_changes = [
        CanonicalOrganizerChange(
            operation=operation,
            id=outgoing.pk,
            changed_fields=fields,
            value=value,
            source_excerpt=excerpt,
        )
    ]

    corrected = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": source_text},
    )

    assert corrected.status == CanonicalizationPlanStatus.APPLIED
    assert [
        (row.raw_name, row.organizer_id is not None) for row in event.eventorganizer_set.all()
    ] == expected
    assert [
        flag["code"]
        for flag in corrected.grounding_flags
        if flag["path"].startswith("organizer_changes.")
    ] == expected_flags
    event.refresh_from_db()
    assert event.description == "Updated announcement."


def test_contact_details_are_never_stored_as_organizers():
    mlda = Organizer.objects.get(catalog_code="machine-learning-and-data-analytics-laboratory")
    text = "MLDA@EEE and Makers Circle: contact @team_captain or captain@example.edu to join."
    payload = complete_payload()
    payload.organizers = [
        CandidateOrganizer(name=name, suggested_organizer_id=organizer_id, source_excerpt=text)
        for name, organizer_id in (
            ("MLDA@EEE", mlda.pk),
            ("Makers Circle", None),
            ("@team_captain", None),
            ("Captain (@team_captain)", None),
            ("captain@example.edu", None),
        )
    ]
    first = make_candidate(payload)
    plan = canonicalize_candidate(
        first.pk, expected_version=first.edit_version, raw_document={"text": text}
    )
    event = plan.target_event
    expected = [("MLDA@EEE", mlda.pk), ("Makers Circle", None)]

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert list(event.eventorganizer_set.values_list("raw_name", "organizer_id")) == expected
    assert [flag["raw_name"] for flag in plan.grounding_flags] == ["Makers Circle"]

    follow_up = make_candidate(payload, identity="follow-up")
    proposal = update_description_proposal(event.pk, "Updated announcement.")
    contact = CanonicalOrganizerValue(
        organizer_id=None,
        raw_name="@team_captain",
        source_excerpt=text,
        role="Captain",
        is_primary=False,
        position=2,
    )
    proposal.organizer_changes = [
        CanonicalOrganizerChange(
            operation=ObjectOperation.ADD, id=None, changed_fields=[], value=contact
        ),
        CanonicalOrganizerChange(
            operation=ObjectOperation.UPDATE,
            id=event.eventorganizer_set.get(raw_name="Makers Circle").pk,
            changed_fields=[OrganizerField.RAW_NAME],
            value=contact.model_copy(),
        ),
    ]
    updated = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": text},
    )

    assert updated.status == CanonicalizationPlanStatus.APPLIED
    assert list(event.eventorganizer_set.values_list("raw_name", "organizer_id")) == expected
    assert not any("captain" in (flag.get("raw_name") or "") for flag in updated.grounding_flags)


@pytest.mark.parametrize(
    "publication_status", [PublicationStatus.DRAFT, PublicationStatus.PUBLISHED]
)
def test_reconciliation_links_existing_raw_name_to_the_models_registry_id(
    publication_status,
):
    mlda = Organizer.objects.get(catalog_code="machine-learning-and-data-analytics-laboratory")
    first = make_candidate(complete_payload())
    event = canonicalize_candidate(first.pk, expected_version=first.edit_version).target_event
    event.publication_status = publication_status
    event.save(update_fields=("publication_status",))
    outgoing = event.eventorganizer_set.create(raw_name="MLDA @ EEE")
    follow_up = make_candidate(complete_payload(), identity="organizer-link")
    proposal = update_description_proposal(event.pk, "Updated announcement.")
    source_text = "A beginner-friendly hackathon under MLDA @ EEE."
    proposal.organizer_changes = [
        CanonicalOrganizerChange(
            operation=ObjectOperation.UPDATE,
            id=outgoing.pk,
            changed_fields=[OrganizerField.ORGANIZER_ID],
            value=CanonicalOrganizerValue(
                organizer_id=mlda.pk,
                raw_name=outgoing.raw_name,
                role=None,
                is_primary=False,
                position=0,
                source_excerpt=source_text,
            ),
        )
    ]

    plan = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": source_text},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    outgoing.refresh_from_db()
    assert outgoing.raw_name == "MLDA @ EEE"
    flags = [
        flag["code"]
        for flag in plan.grounding_flags
        if flag["path"].startswith("organizer_changes.")
    ]
    assert outgoing.organizer_id == mlda.pk
    assert flags == []


@pytest.mark.parametrize("change_link", [False, True])
def test_organizer_update_preserves_an_existing_id_when_no_replacement_can_be_saved(
    change_link,
):
    organizer = Organizer.objects.create(name="Robotics Club", normalized_name="robotics club")
    first = make_candidate(complete_payload())
    event = canonicalize_candidate(first.pk, expected_version=first.edit_version).target_event
    outgoing = event.eventorganizer_set.create(organizer=organizer, raw_name="Robotics Club")
    follow_up = make_candidate(complete_payload(), identity="followup")
    proposal = update_description_proposal(event.pk, "Updated announcement.")
    source_text = "The announcement now uses the short name Robotics."
    proposal.organizer_changes = [
        CanonicalOrganizerChange(
            operation=ObjectOperation.UPDATE,
            id=outgoing.pk,
            changed_fields=[
                OrganizerField.ORGANIZER_ID if change_link else OrganizerField.RAW_NAME
            ],
            source_excerpt=source_text,
            value=CanonicalOrganizerValue(
                organizer_id=999999 if change_link else None,
                raw_name=None if change_link else "Robotics",
                role=None,
                is_primary=False,
                position=0,
                source_excerpt=source_text,
            ),
        )
    ]

    plan = canonicalize_candidate(
        follow_up.pk,
        expected_version=follow_up.edit_version,
        decision=proposal,
        raw_document={"text": source_text},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    outgoing.refresh_from_db()
    assert outgoing.organizer_id == organizer.pk
    assert outgoing.raw_name == ("Robotics Club" if change_link else "Robotics")
    assert [
        flag["code"]
        for flag in plan.grounding_flags
        if flag["path"].startswith("organizer_changes.")
    ] == (["ORGANIZER_ID_UNSUPPORTED"] if change_link else [])
