import pytest
from events.api.serializers import OrganizerSerializer
from ingestion.canonicalization.workflow import canonicalize_candidate
from ingestion.contracts import (
    CandidateOrganizer,
    CanonicalOrganizerChange,
    CanonicalOrganizerValue,
    ObjectOperation,
    OrganizerField,
)
from ingestion.models import CanonicalizationPlanStatus
from organizers.models import Organizer, OrganizerAlias

from tests.backend.ingestion.canonicalization.canonicalization_test_support import (
    complete_payload,
    make_candidate,
    update_description_proposal,
)

pytestmark = pytest.mark.django_db


def test_add_keeps_supported_id_and_raw_fallbacks():
    robotics = Organizer.objects.create(
        name="NTU Robotics Club", normalized_name="ntu robotics club"
    )
    OrganizerAlias.objects.create(organizer=robotics, name="Robotics")
    payload = complete_payload()
    excerpt = "Co-hosted by Robotics, Makers Circle and Design Collective."
    payload.organizers = [
        CandidateOrganizer(
            name="Robotics", suggested_organizer_id=robotics.pk, source_excerpt=excerpt
        ),
        CandidateOrganizer(
            name="Makers Circle", suggested_organizer_id=robotics.pk, source_excerpt=excerpt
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
        ("Robotics", robotics.pk),
        ("Makers Circle", None),
        ("Design Collective", None),
    ]
    assert [(row["id"], row["name"]) for row in OrganizerSerializer(rows, many=True).data] == [
        (robotics.pk, "NTU Robotics Club"),
        (None, "Makers Circle"),
        (None, "Design Collective"),
    ]
    assert {flag["code"] for flag in plan.grounding_flags} == {
        "ORGANIZER_ID_MISSING",
        "ORGANIZER_ID_UNSUPPORTED",
    }


@pytest.mark.parametrize("forwarded_from", [None, "another channel"])
def test_implicit_organizer_requires_original_post_from_associated_source(forwarded_from):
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
        raw_document={"text": excerpt, "forwarded_from": forwarded_from},
    )

    assert plan.status == CanonicalizationPlanStatus.APPLIED
    assert list(plan.target_event.organizers.all()) == ([robotics] if not forwarded_from else [])


@pytest.mark.parametrize(
    ("operation", "excerpt", "expected"),
    [
        (ObjectOperation.REMOVE, "Robotics Club is no longer hosting.", []),
        (ObjectOperation.REMOVE, "The workshop starts later.", [("Robotics Club", True)]),
        (
            ObjectOperation.REMOVE,
            "Robotics Club might hand over the event.",
            [("Robotics Club", True)],
        ),
        (
            ObjectOperation.UPDATE,
            "Makers Circle replaces Robotics Club as host.",
            [("Makers Circle", False)],
        ),
    ],
)
def test_explicit_correction_can_remove_or_replace_an_organizer(operation, excerpt, expected):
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
        raw_document={"text": excerpt},
    )

    assert corrected.status == CanonicalizationPlanStatus.APPLIED
    assert [
        (row.raw_name, row.organizer_id is not None) for row in event.eventorganizer_set.all()
    ] == expected
