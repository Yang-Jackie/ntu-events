from typing import Any

from events.models import EventAudience, EventFormat, EventPurpose, EventTopic

from ingestion.contracts import (
    CanonicalEventCreate,
    CanonicalizationAction,
    CanonicalizationDecision,
    CanonicalizationProposal,
    CanonicalOccurrenceValue,
    CanonicalOrganizerValue,
    CanonicalRegistrationValue,
    EventCandidatePayload,
    ObjectOperation,
    OccurrenceField,
    RegistrationScope,
    TimePrecision,
)
from ingestion.http_urls import is_valid_http_url

CLASSIFICATION_FACETS = {
    "formats": EventFormat,
    "topics": EventTopic,
    "purposes": EventPurpose,
    "audiences": EventAudience,
}


ALL_DAY_IGNORED_FIELDS = {
    OccurrenceField.START_TIME,
    OccurrenceField.END_TIME,
    OccurrenceField.TIME_PRECISION,
}


def proposal_from_decision(
    decision: CanonicalizationDecision, payload: EventCandidatePayload
) -> CanonicalizationProposal:
    """Turn the model's answer into a proposal, building a new Event from the candidate."""
    if decision.action == CanonicalizationAction.ADD:
        return automatic_add_proposal(payload, reasoning=decision.reasoning)
    values = {name: getattr(decision, name) for name in CanonicalizationDecision.model_fields}
    return CanonicalizationProposal(**values, add_event=None)


def automatic_add_proposal(
    payload: EventCandidatePayload,
    *,
    reasoning: str = "No deterministic canonical Event match was found.",
) -> CanonicalizationProposal:
    organizers = [
        CanonicalOrganizerValue(
            organizer_id=source.suggested_organizer_id,
            raw_name=source.name,
            source_excerpt=source.source_excerpt,
            role=source.role,
            is_primary=source.is_primary,
            position=position,
        )
        for position, source in enumerate(payload.organizers)
        if source.name or source.suggested_organizer_id is not None
    ]
    occurrences = [
        CanonicalOccurrenceValue(
            client_ref=item.local_ref,
            label=item.label,
            sequence=None,
            start_date=item.start_date,
            start_time=item.start_time,
            end_date=item.end_date,
            end_time=item.end_time,
            time_precision=item.time_precision,
            is_all_day=item.is_all_day,
            attendance_mode=item.attendance_mode,
            raw_location_text=item.raw_location,
            meeting_url=item.meeting_url,
            occurrence_status=item.status,
            venue_ids=item.suggested_venue_ids,
            venue_source_excerpt=item.venue_source_excerpt,
        )
        for item in payload.occurrences
    ]
    registrations = [
        CanonicalRegistrationValue(
            name=item.name,
            scope=item.scope,
            occurrence_id=None,
            occurrence_client_ref=(
                item.occurrence_ref if item.scope == RegistrationScope.OCCURRENCE else None
            ),
            url=item.url,
            opens_date=item.opens_date,
            opens_time=item.opens_time,
            closes_date=item.closes_date,
            closes_time=item.closes_time,
            instructions=item.instructions,
        )
        for item in payload.registrations
    ]
    return CanonicalizationProposal(
        action=CanonicalizationAction.ADD,
        target_event_id=None,
        reasoning=reasoning,
        add_event=CanonicalEventCreate(
            title=(payload.title or "").strip(),
            description=payload.description,
            notes=payload.notes,
            image_reference=payload.image_url,
            audience_notes=None,
            **{
                facet: list(getattr(payload, facet).supported_codes)
                for facet in CLASSIFICATION_FACETS
            },
            organizers=organizers,
            occurrences=occurrences,
            registrations=registrations,
        ),
        event_changes=[],
        classification_changes=[],
        organizer_changes=[],
        occurrence_changes=[],
        registration_changes=[],
    )


def _tidy_new_occurrence(item: CanonicalOccurrenceValue) -> None:
    if item.is_all_day or item.time_precision == TimePrecision.DATE_ONLY:
        item.start_time = None
        item.end_time = None
    if item.time_precision == TimePrecision.EXACT and item.start_time is None:
        item.time_precision = TimePrecision.UNKNOWN
    if item.start_time is None or item.end_date is None:
        item.end_time = None
    if not is_valid_http_url(item.meeting_url):
        item.meeting_url = None


def tidy_occurrence_changes(proposal: CanonicalizationProposal, target) -> None:
    """Tidy sessions an UPDATE adds, and ignore times it gives to an all-day session."""
    all_day_ids = set(target.occurrences.filter(is_all_day=True).values_list("pk", flat=True))
    kept = []
    for change in proposal.occurrence_changes:
        fields = change.changed_fields
        if change.operation == ObjectOperation.ADD:
            _tidy_new_occurrence(change.value)
        elif (
            change.operation == ObjectOperation.UPDATE
            and change.id in all_day_ids
            and (OccurrenceField.IS_ALL_DAY not in fields or change.value.is_all_day)
        ):
            change.changed_fields = [item for item in fields if item not in ALL_DAY_IGNORED_FIELDS]
            if not change.changed_fields:
                continue
        kept.append(change)
    proposal.occurrence_changes = kept


def tidy_new_event(event: CanonicalEventCreate) -> list[dict[str, Any]]:
    """Leave out values a new Event cannot store, so one of them does not reject the plan.

    Omitted classification codes are flagged because they may need a catalog change.
    """
    if not is_valid_http_url(event.image_reference):
        event.image_reference = None
    for item in event.occurrences:
        _tidy_new_occurrence(item)
    for item in event.registrations:
        if not is_valid_http_url(item.url):
            item.url = None
        if item.opens_date is None:
            item.opens_time = None
        if item.closes_date is None:
            item.closes_time = None
    event.registrations = [
        item
        for item in event.registrations
        if (item.name or "").strip()
        or item.url
        or (item.instructions or "").strip()
        or item.opens_date
        or item.closes_date
    ]

    flags = []
    for facet, model in CLASSIFICATION_FACETS.items():
        codes = getattr(event, facet)
        active = set(
            model.objects.filter(is_active=True, code__in=codes).values_list("code", flat=True)
        )
        if omitted := sorted(set(codes) - active):
            setattr(event, facet, [code for code in codes if code in active])
            flags.append(
                {
                    "code": "UNSUPPORTED_CLASSIFICATION_OMITTED",
                    "path": f"add_event.{facet}",
                    "message": f"Unsupported {facet} codes were left out of the new Event.",
                    "codes": omitted,
                }
            )
    return flags
