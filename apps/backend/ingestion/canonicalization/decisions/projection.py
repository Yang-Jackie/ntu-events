from typing import Any

from events.models import EventCategory, EventPerk, EventTopic

from ingestion.contracts import (
    CanonicalEventCreate,
    CanonicalizationAction,
    CanonicalizationDecision,
    CanonicalizationProposal,
    CanonicalOccurrenceValue,
    CanonicalOrganizerValue,
    CanonicalRegistrationValue,
    ClassificationKind,
    EventCandidatePayload,
    ObjectOperation,
    OccurrenceField,
    RegistrationScope,
    RegistrationStatus,
    TimePrecision,
)
from ingestion.http_urls import is_valid_http_url

CLASSIFICATION_FACETS = {
    "categories": EventCategory,
    "topics": EventTopic,
    "perks": EventPerk,
}
FACET_BY_KIND = {
    ClassificationKind.CATEGORY: "categories",
    ClassificationKind.TOPIC: "topics",
    ClassificationKind.PERK: "perks",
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
            status=item.status,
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
            audience_notes=payload.audience_notes,
            price=payload.price,
            **{facet: list(getattr(payload, facet)) for facet in CLASSIFICATION_FACETS},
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


def tidy_update(proposal: CanonicalizationProposal, target) -> list[dict[str, Any]]:
    """Leave out the values of an UPDATE that would reject the whole plan but can be ignored.

    These are times given to an all-day session and unsupported classification codes.
    """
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

    flags = []
    classification_changes = []
    for change in proposal.classification_changes:
        facet = FACET_BY_KIND[change.kind]
        supported, flag = _supported_codes(facet, change.codes, "classification_changes")
        if flag:
            flags.append(flag)
            # An empty replacement would clear every label of this kind.
            if not supported:
                continue
            change.codes = supported
        classification_changes.append(change)
    proposal.classification_changes = classification_changes
    return flags


def _supported_codes(
    facet: str, codes: list[str], path: str
) -> tuple[list[str], dict[str, Any] | None]:
    """Return the active codes, and a flag for the others because they may need a catalog change."""
    active = set(
        CLASSIFICATION_FACETS[facet]
        .objects.filter(is_active=True, code__in=codes)
        .values_list("code", flat=True)
    )
    omitted = sorted(set(codes) - active)
    if not omitted:
        return codes, None
    return [code for code in codes if code in active], {
        "code": "UNSUPPORTED_CLASSIFICATION_OMITTED",
        "path": path,
        "message": f"Unsupported {facet} codes were left out.",
        "codes": omitted,
    }


def tidy_new_event(event: CanonicalEventCreate) -> list[dict[str, Any]]:
    """Leave out values a new Event cannot store, so one of them does not reject the plan."""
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
        or item.status != RegistrationStatus.UNKNOWN
    ]

    flags = []
    for facet in CLASSIFICATION_FACETS:
        supported, flag = _supported_codes(facet, getattr(event, facet), f"add_event.{facet}")
        if flag:
            setattr(event, facet, supported)
            flags.append(flag)
    return flags
