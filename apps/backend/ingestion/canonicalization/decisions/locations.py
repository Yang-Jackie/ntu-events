"""Check model-selected venues before applying automatic proposals."""

import re

from django.db.models import Prefetch
from events.models import EventOccurrence
from venues.models import VenueAlias, reviewed_venues
from venues.resolution import VenueResolver, normalize_location, venue_labels

from ingestion.canonicalization.decisions.grounding import flag_source_excerpt
from ingestion.contracts import AttendanceMode, ObjectOperation, OccurrenceField


def supported_venue_ids(resolver, raw_location, attendance_mode, proposed_ids):
    if attendance_mode == AttendanceMode.ONLINE or not proposed_ids:
        return []
    supported = set(resolver.resolve(raw_location).venue_ids)
    return list(dict.fromkeys(pk for pk in proposed_ids if pk in supported))


def check_proposal_locations(proposal, *, draft: bool, source_text: str):
    resolver = None if draft else VenueResolver()
    normalized_source = normalize_location(source_text) if draft else ""
    flags = []

    def resolve(value, *, path, raw_location, attendance_mode):
        previous = value.venue_ids or []
        if resolver is None:
            eligible = (
                {
                    venue.pk: venue
                    for venue in reviewed_venues()
                    .filter(pk__in=previous)
                    .prefetch_related(
                        Prefetch("aliases", queryset=VenueAlias.objects.filter(is_verified=True))
                    )
                }
                if attendance_mode != AttendanceMode.ONLINE and previous
                else {}
            )
            ids = list(dict.fromkeys(pk for pk in previous if pk in eligible))
            unmentioned = [
                pk for pk in ids if not _venue_mentioned(eligible[pk], normalized_source)
            ]
            if unmentioned:
                flags.append(
                    {
                        "code": "VENUE_LABEL_NOT_FOUND",
                        "path": f"{path}.venue_ids",
                        "message": "The source has no registered label for these selected venues.",
                        "venue_ids": unmentioned,
                        "raw_location_text": raw_location,
                    }
                )
            if attendance_mode != AttendanceMode.ONLINE and (previous or raw_location):
                flag_source_excerpt(
                    flags,
                    source_text=source_text,
                    excerpt=value.venue_source_excerpt or value.raw_location_text,
                    path=f"{path}.venue_source_excerpt",
                )
            dropped_ids = set(ids) != set(previous)
            message = "The occurrence has missing or ineligible venue IDs."
        else:
            ids = supported_venue_ids(resolver, raw_location, attendance_mode, previous)
            dropped_ids = ids != previous
            message = "Missing or unsupported venue IDs for this location wording."
        value.venue_ids = ids
        if dropped_ids or (raw_location and not ids and attendance_mode != AttendanceMode.ONLINE):
            flags.append(
                {
                    "code": "VENUE_ID_UNSUPPORTED" if previous else "VENUE_ID_MISSING",
                    "path": f"{path}.venue_ids",
                    "message": message,
                    "raw_location_text": raw_location,
                    "suggested_venue_ids": previous,
                    "resolved_venue_ids": ids,
                }
            )

    if proposal.add_event:
        for index, value in enumerate(proposal.add_event.occurrences):
            resolve(
                value,
                path=f"add_event.occurrences.{index}",
                raw_location=value.raw_location_text,
                attendance_mode=value.attendance_mode,
            )
    location_fields = {
        OccurrenceField.RAW_LOCATION_TEXT,
        OccurrenceField.VENUE_IDS,
        OccurrenceField.ATTENDANCE_MODE,
    }
    for index, change in enumerate(proposal.occurrence_changes):
        if change.value is None or change.operation == ObjectOperation.REMOVE:
            continue
        value = change.value
        if change.operation == ObjectOperation.ADD:
            raw, mode = value.raw_location_text, value.attendance_mode
        elif location_fields.intersection(change.changed_fields):
            current = EventOccurrence.objects.filter(
                pk=change.id, event_id=proposal.target_event_id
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
            path=f"occurrence_changes.{index}.value",
            raw_location=raw,
            attendance_mode=mode,
        )
    return flags


def _venue_mentioned(venue, normalized_source: str) -> bool:
    labels = map(normalize_location, venue_labels(venue))
    return any(
        label and re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", normalized_source)
        for label in labels
    )
