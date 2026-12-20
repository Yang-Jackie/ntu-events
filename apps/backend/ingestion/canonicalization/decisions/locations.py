"""Check model-selected venues against reviewed location wording."""

from events.models import EventOccurrence
from venues.resolution import VenueResolver

from ingestion.contracts import AttendanceMode, ObjectOperation, OccurrenceField


def supported_venue_ids(resolver, raw_location, attendance_mode, proposed_ids):
    if attendance_mode == AttendanceMode.ONLINE or not proposed_ids:
        return []
    supported = set(resolver.resolve(raw_location).venue_ids)
    return list(dict.fromkeys(pk for pk in proposed_ids if pk in supported))


def check_proposal_locations(proposal):
    effective = proposal.model_copy(deep=True)
    resolver = VenueResolver()
    flags = []

    def resolve(value, *, path, raw_location, attendance_mode):
        previous = value.venue_ids or []
        ids = supported_venue_ids(resolver, raw_location, attendance_mode, previous)
        value.venue_ids = ids
        if ids != previous or (
            raw_location and not ids and attendance_mode != AttendanceMode.ONLINE
        ):
            flags.append(
                {
                    "code": "VENUE_ID_UNSUPPORTED" if previous else "VENUE_ID_MISSING",
                    "path": path,
                    "message": "Missing or unsupported venue IDs for this location wording.",
                    "raw_location_text": raw_location,
                    "suggested_venue_ids": previous,
                    "resolved_venue_ids": ids,
                }
            )

    if effective.add_event:
        for index, value in enumerate(effective.add_event.occurrences):
            resolve(
                value,
                path=f"add_event.occurrences.{index}.venue_ids",
                raw_location=value.raw_location_text,
                attendance_mode=value.attendance_mode,
            )
    location_fields = {
        OccurrenceField.RAW_LOCATION_TEXT,
        OccurrenceField.VENUE_IDS,
        OccurrenceField.ATTENDANCE_MODE,
    }
    for index, change in enumerate(effective.occurrence_changes):
        if change.value is None or change.operation == ObjectOperation.REMOVE:
            continue
        value = change.value
        if change.operation == ObjectOperation.ADD:
            raw, mode = value.raw_location_text, value.attendance_mode
        elif location_fields.intersection(change.changed_fields):
            current = EventOccurrence.objects.filter(
                pk=change.id, event_id=effective.target_event_id
            ).first()
            if current is None:
                continue  # Ordinary ownership validation rejects this change.
            raw = (
                value.raw_location_text
                if OccurrenceField.RAW_LOCATION_TEXT in change.changed_fields
                else current.raw_location_text
            )
            mode = (
                value.attendance_mode
                if OccurrenceField.ATTENDANCE_MODE in change.changed_fields
                else current.attendance_mode
            )
            if OccurrenceField.VENUE_IDS not in change.changed_fields:
                if (
                    OccurrenceField.RAW_LOCATION_TEXT not in change.changed_fields
                    and mode != AttendanceMode.ONLINE
                ):
                    continue
                value.venue_ids = []
                change.changed_fields.append(OccurrenceField.VENUE_IDS)
        else:
            continue  # A description/time update does not overwrite the owner's location.
        resolve(
            value,
            path=f"occurrence_changes.{index}.value.venue_ids",
            raw_location=raw,
            attendance_mode=mode,
        )
    return effective, flags
