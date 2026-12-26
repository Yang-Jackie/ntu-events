from __future__ import annotations

import json
from typing import Any

from ingestion.canonicalization.snapshots import event_snapshot
from ingestion.contracts import (
    EventCandidatePayload,
)
from ingestion.models import (
    CandidateMatch,
    CanonicalizationPlanStatus,
    EventCandidate,
)
from ingestion.raw_storage import RawContentStorage
from ingestion.reference_data import build_candidate_reference_data

HISTORY_POST_LIMIT = 20


def build_canonicalization_context(
    candidate: EventCandidate,
    payload: EventCandidatePayload,
    *,
    raw_document: dict[str, Any],
    match_snapshot: list[dict[str, Any]],
    storage: RawContentStorage,
    checked_organizer_ids: set[int] | None = None,
    checked_venue_ids: set[int] | None = None,
) -> dict[str, Any]:
    return {
        "event_candidate": {
            "id": candidate.pk,
            "version": candidate.edit_version,
            "effective_payload": payload.model_dump(mode="json"),
        },
        "raw_document": raw_document,
        "other_items_in_post": list(
            candidate.extraction_run.candidates.exclude(pk=candidate.pk)
            .exclude(title="")
            .values_list("title", flat=True)
        ),
        "possible_matches": [
            {**record, "post_history": event_post_history(record["event_id"], candidate, storage)}
            for record in match_snapshot
        ],
        "catalog": build_candidate_reference_data(),
        "checked_organizer_ids": sorted(checked_organizer_ids or ()),
        "checked_venue_ids": sorted(checked_venue_ids or ()),
        "source_organizer_id": candidate.source_representation.source.organization_id,
    }


def event_post_history(
    event_id: int, new_candidate: EventCandidate, storage: RawContentStorage
) -> list[dict[str, Any]]:
    """List an Event's linked posts from oldest to newest, marking where the new post falls."""
    candidates = EventCandidate.objects.filter(
        canonicalization_plan__target_event_id=event_id,
        canonicalization_plan__status=CanonicalizationPlanStatus.APPLIED,
    ).select_related("source_representation__source", "extraction_run__raw_source_document")
    # One post can yield several candidates for the same Event; list its text once.
    by_document = {item.extraction_run.raw_source_document_id: item for item in candidates}
    linked = sorted(by_document.values(), key=_chronological_key)
    if len(linked) > HISTORY_POST_LIMIT:
        linked = [linked[0], *linked[-(HISTORY_POST_LIMIT - 1) :]]

    history = []
    for item in sorted([*linked, new_candidate], key=_chronological_key):
        representation = item.source_representation
        published_at = representation.published_at
        post = {"published_at": published_at.isoformat() if published_at else None}
        if item is new_candidate:
            history.append({**post, "is_new_post": True})
            continue
        if representation.pk == new_candidate.source_representation_id:
            post["is_earlier_version"] = True
        raw_document = load_raw_document(item, storage)
        history.append(
            {
                **post,
                "source": representation.source.name,
                "source_url": representation.source_url,
                "text": raw_document.get("text") or "",
                "links": raw_document.get("links") or [],
            }
        )
    return history


def load_raw_document(candidate: EventCandidate, storage: RawContentStorage) -> dict[str, Any]:
    storage_key = candidate.extraction_run.raw_source_document.storage_key
    payload = json.loads(storage.load(storage_key))
    if not isinstance(payload, dict):
        raise ValueError(f"Raw document {storage_key!r} must contain a JSON object")
    return payload


def _chronological_key(candidate: EventCandidate) -> tuple[Any, ...]:
    representation = candidate.source_representation
    return (
        representation.published_at or representation.first_seen_at,
        representation.pk,
        candidate.extraction_run.raw_source_document_id,
    )


def match_record(match: CandidateMatch) -> dict[str, Any]:
    return {
        "event_id": match.event_id,
        "rank": match.rank,
        "match_percentage": round(float(match.score) * 100, 2),
        "signals": match.signals,
        "event": event_snapshot(match.event),
    }
