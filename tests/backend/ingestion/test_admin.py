import json
from datetime import date
from urllib.parse import urlencode

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from events.models import Event, EventOccurrence
from ingestion.models import (
    CandidateStatus,
    EventCandidate,
    ExtractionRun,
    IngestionJob,
    IngestionRequest,
    MessageScreening,
    ModelInvocation,
)
from organizers.models import Organizer
from sources.models import RawSourceDocument, Source, SourceRepresentation
from venues.models import Building, Venue, VenueAlias

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "model",
    [
        Source,
        SourceRepresentation,
        RawSourceDocument,
        IngestionRequest,
        IngestionJob,
        ModelInvocation,
        MessageScreening,
        ExtractionRun,
        EventCandidate,
        Organizer,
        Building,
        Venue,
        VenueAlias,
        Event,
        EventOccurrence,
    ],
)
def test_core_models_are_registered_in_admin(model) -> None:
    assert admin.site.is_registered(model)


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:sources_source_changelist",
        "admin:ingestion_eventcandidate_changelist",
        "admin:organizers_organizer_changelist",
        "admin:venues_building_changelist",
        "admin:events_event_changelist",
    ],
)
def test_core_admin_change_lists_are_accessible(client, url_name: str) -> None:
    user_model = get_user_model()
    superuser = user_model.objects.create_superuser(
        username=f"admin-{url_name}",
        email="admin@example.com",
        password="test-password",
    )
    client.force_login(superuser)

    response = client.get(reverse(url_name))

    assert response.status_code == 200


def test_processed_candidate_admin_is_read_only_and_presents_payload_summary(client) -> None:
    now = timezone.now()
    source = Source.objects.create(
        name="Candidate source",
        source_type="PUBLIC_CHANNEL",
        adapter_key="test",
    )
    representation = SourceRepresentation.objects.create(
        source=source,
        external_identifier="message-1",
        first_seen_at=now,
        last_seen_at=now,
    )
    document = RawSourceDocument.objects.create(
        source_representation=representation,
        fetched_at=now,
        storage_key="raw/message-1.json",
        content_hash="a" * 64,
        processing_status="PROCESSED",
    )
    extraction = ExtractionRun.objects.create(
        raw_source_document=document,
        extractor_type="test",
        extractor_version="1",
        started_at=now,
        status="SUCCEEDED",
    )
    payload = {
        "schema_version": "event-candidate-v6",
        "observation_type": "UNKNOWN",
        "title": "Online candidate",
        "description": "Details are available.",
        "notes": "Doors open at 18:30.",
        "audience_notes": "Hall XI residents",
        "price": "$18",
        "categories": ["FUN", "COMMUNITY"],
        "perks": ["LUCKY_DRAW"],
    }
    candidate = EventCandidate.objects.create(
        extraction_run=extraction,
        source_representation=representation,
        candidate_index=0,
        schema_version="event-candidate-v6",
        extracted_payload=payload,
        effective_payload=payload,
        title="Online candidate",
        status=CandidateStatus.PROCESSED,
    )
    user_model = get_user_model()
    superuser = user_model.objects.create_superuser(
        username="candidate-admin",
        email="admin@example.com",
        password="test-password",
    )
    client.force_login(superuser)

    response = client.get(reverse("admin:ingestion_eventcandidate_change", args=[candidate.pk]))

    assert response.status_code == 200
    assert b"Candidate overview" in response.content
    assert b"Online candidate" in response.content
    assert b"Notes: Doors open at 18:30." in response.content
    assert b"Who can go: Hall XI residents" in response.content
    assert b"Price: $18" in response.content
    assert b"Categories: FUN, COMMUNITY" in response.content
    assert b"Perks: LUCKY_DRAW" in response.content
    assert b'name="_save"' not in response.content


def test_admin_repair_moves_blocked_candidate_to_ready_without_processing(client) -> None:
    now = timezone.now()
    source = Source.objects.create(
        name="Review Admin source",
        source_type="PUBLIC_CHANNEL",
        adapter_key="test",
    )
    representation = SourceRepresentation.objects.create(
        source=source,
        external_identifier="review-message-1",
        first_seen_at=now,
        last_seen_at=now,
    )
    document = RawSourceDocument.objects.create(
        source_representation=representation,
        fetched_at=now,
        storage_key="raw/review-message-1.json",
        content_hash="b" * 64,
        processing_status="PROCESSED",
    )
    extraction = ExtractionRun.objects.create(
        raw_source_document=document,
        extractor_type="test",
        extractor_version="1",
        started_at=now,
        status="SUCCEEDED",
    )
    extracted_payload = {
        "schema_version": "event-candidate-v6",
        "observation_type": "UNKNOWN",
        "title": "Original title",
    }
    candidate = EventCandidate.objects.create(
        extraction_run=extraction,
        source_representation=representation,
        candidate_index=0,
        schema_version="event-candidate-v6",
        extracted_payload=extracted_payload,
        effective_payload=extracted_payload,
        title="Original title",
        status=CandidateStatus.BLOCKED,
        validation_issues=[
            {
                "code": "TITLE_ONLY",
                "path": "title",
                "message": "A title alone is not enough.",
                "severity": "ERROR",
                "blocks_canonicalization": True,
            }
        ],
    )
    user_model = get_user_model()
    superuser = user_model.objects.create_superuser(
        username="review-admin",
        email="admin@example.com",
        password="test-password",
    )
    client.force_login(superuser)

    response = client.post(
        reverse("admin:ingestion_eventcandidate_change", args=[candidate.pk]),
        {
            "effective_payload": json.dumps(
                {
                    "schema_version": "event-candidate-v6",
                    "observation_type": "UNKNOWN",
                    "title": "Corrected by reviewer",
                    "description": "Original description.",
                }
            ),
            "reviewer_notes": "Title checked against the source.",
            "expected_version": candidate.edit_version,
            "_save": "Save",
        },
    )

    assert response.status_code == 302
    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.READY
    assert candidate.edit_version == 2
    assert candidate.has_manual_edits is True
    assert candidate.edited_by == superuser
    assert candidate.extracted_payload == extracted_payload
    assert not hasattr(candidate, "canonicalization_plan")


def test_event_admin_links_to_its_occurrences(client) -> None:
    event = Event.objects.create(
        slug="linked-event",
        title="Linked event",
        normalized_title="linked event",
    )
    occurrence = EventOccurrence.objects.create(
        event=event,
        sequence=1,
        start_date=date(2026, 9, 1),
        time_precision="DATE_ONLY",
    )
    user_model = get_user_model()
    superuser = user_model.objects.create_superuser(
        username="event-link-admin",
        email="admin@example.com",
        password="test-password",
    )
    client.force_login(superuser)
    occurrence_url = reverse("admin:events_eventoccurrence_change", args=[occurrence.pk])
    occurrence_list_url = reverse("admin:events_eventoccurrence_changelist")
    filtered_url = f"{occurrence_list_url}?{urlencode({'event__id__exact': event.pk})}"

    event_list_response = client.get(reverse("admin:events_event_changelist"))
    event_detail_response = client.get(reverse("admin:events_event_change", args=[event.pk]))
    filtered_response = client.get(filtered_url)

    assert event_list_response.status_code == 200
    assert filtered_url.encode() in event_list_response.content
    assert b"1 occurrence" in event_list_response.content
    assert event_detail_response.status_code == 200
    assert occurrence_url.encode() in event_detail_response.content
    assert filtered_response.status_code == 200
    assert b"Linked event" in filtered_response.content
