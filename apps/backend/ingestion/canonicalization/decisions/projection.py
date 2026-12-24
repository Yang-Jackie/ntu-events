from typing import Any

from events.models import EventAudience, EventFormat, EventPurpose, EventTopic

from ingestion.contracts import (
    CanonicalEventCreate,
    CanonicalizationAction,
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


def automatic_add_proposal(payload: EventCandidatePayload) -> CanonicalizationProposal:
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
    occurrences = []
    projected_occurrence_refs: set[str] = set()
    for item in payload.occurrences:
        if item.start_date is None:
            continue
        occurrences.append(
            CanonicalOccurrenceValue(
                client_ref=item.local_ref,
                label=item.label,
                sequence=len(occurrences) + 1,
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
        )
        projected_occurrence_refs.add(item.local_ref)

    registrations = []
    for item in payload.registrations:
        if (
            item.scope == RegistrationScope.OCCURRENCE
            and item.occurrence_ref not in projected_occurrence_refs
        ):
            continue
        registrations.append(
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
        )
    return CanonicalizationProposal(
        action=CanonicalizationAction.ADD,
        target_event_id=None,
        reasoning="No deterministic canonical Event match was found.",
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


def tidy_occurrence_changes(proposal: CanonicalizationProposal, target) -> list[dict[str, Any]]:
    """Tidy sessions an UPDATE adds, and ignore times it gives to an all-day session.

    Ignored times are flagged because the session may no longer be all-day.
    """
    all_day_ids = set(target.occurrences.filter(is_all_day=True).values_list("pk", flat=True))
    flags = []
    kept = []
    for change in proposal.occurrence_changes:
        value = change.value
        fields = change.changed_fields
        if change.operation == ObjectOperation.ADD and value is not None:
            _tidy_new_occurrence(value)
        elif (
            change.operation == ObjectOperation.UPDATE
            and value is not None
            and change.id in all_day_ids
            and (OccurrenceField.IS_ALL_DAY not in fields or value.is_all_day)
        ):
            times = {
                name: getattr(value, name).isoformat()
                for name in ("start_time", "end_time")
                if OccurrenceField(name.upper()) in fields and getattr(value, name) is not None
            }
            if times:
                ignored = {OccurrenceField.START_TIME, OccurrenceField.END_TIME}
                if value.time_precision == TimePrecision.EXACT:
                    ignored.add(OccurrenceField.TIME_PRECISION)
                change.changed_fields = [field for field in fields if field not in ignored]
                flags.append(
                    {
                        "code": "ALL_DAY_OCCURRENCE_TIMES_OMITTED",
                        "path": "occurrence_changes",
                        "message": "Times proposed for an all-day occurrence were left out.",
                        "occurrence_id": change.id,
                        **times,
                    }
                )
                if not change.changed_fields:
                    continue
        kept.append(change)
    proposal.occurrence_changes = kept
    return flags


def tidy_new_event(event: CanonicalEventCreate) -> list[dict[str, Any]]:
    """Leave out values a new Event cannot store, so one of them does not reject the plan.

    Extraction and the reconciliation model can both supply such values. Omitted
    classification codes are flagged because they may need a catalog change.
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
