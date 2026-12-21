"""Prepare newly added occurrences for canonicalization plans."""

from itertools import chain
from typing import Any

from django.db import connection

from ingestion.contracts import ObjectOperation, OccurrenceField, RegistrationScope


def omit_undated_occurrence_additions(proposal) -> list[dict[str, Any]]:
    """Remove new occurrences without a start date and registrations scoped to them.

    A source can name a session without dating it. Canonical occurrences require
    a start date, so the session is flagged for review instead of rejecting the
    rest of the plan. Flag paths refer to the unchanged generated proposal.
    """
    flags: list[dict[str, Any]] = []
    omitted: set[str | None] = set()
    kept: set[str | None] = set()

    def keep_occurrence(path: str, value) -> bool:
        if value is None or value.start_date is not None:
            kept.add(value and value.client_ref)
            return True
        omitted.add(value.client_ref)
        flags.append(
            {
                "code": "UNDATED_OCCURRENCE_OMITTED",
                "path": path,
                "message": "A proposed new occurrence has no start date and was left out.",
                "label": value.label,
                "raw_location_text": value.raw_location_text,
            }
        )
        return False

    if proposal.add_event is not None:
        proposal.add_event.occurrences = [
            item
            for index, item in enumerate(proposal.add_event.occurrences)
            if keep_occurrence(f"add_event.occurrences.{index}", item)
        ]
    proposal.occurrence_changes = [
        change
        for index, change in enumerate(proposal.occurrence_changes)
        if change.operation != ObjectOperation.ADD
        or keep_occurrence(f"occurrence_changes.{index}", change.value)
    ]
    omitted -= kept | {None}
    if not omitted:
        return flags

    def keep_registration(path: str, value) -> bool:
        if (
            value is None
            or value.scope != RegistrationScope.OCCURRENCE
            or value.occurrence_client_ref not in omitted
        ):
            return True
        flags.append(
            {
                "code": "UNDATED_OCCURRENCE_REGISTRATION_OMITTED",
                "path": path,
                "message": "A registration for an omitted undated occurrence was left out.",
                "name": value.name,
                "url": value.url,
            }
        )
        return False

    if proposal.add_event is not None:
        proposal.add_event.registrations = [
            item
            for index, item in enumerate(proposal.add_event.registrations)
            if keep_registration(f"add_event.registrations.{index}", item)
        ]
    proposal.registration_changes = [
        change
        for index, change in enumerate(proposal.registration_changes)
        if keep_registration(f"registration_changes.{index}", change.value)
    ]
    return flags


def resulting_occurrence_sequences(event, changes) -> list[int | None]:
    existing = dict(event.occurrences.values_list("pk", "sequence"))
    additions = []
    for change in changes:
        if change.operation == ObjectOperation.REMOVE:
            existing.pop(change.id, None)
        elif change.value is None:
            continue  # Operation-shape validation handles missing values.
        elif change.operation == ObjectOperation.ADD:
            additions.append(change.value.sequence)
        elif OccurrenceField.SEQUENCE in change.changed_fields:
            existing[change.id] = change.value.sequence
    return [*existing.values(), *additions]


def assign_missing_occurrence_sequences(proposal, target) -> None:
    """Fill omitted numbers on newly added occurrences before plan validation."""
    if proposal.add_event is not None:
        occurrences = proposal.add_event.occurrences
        sequences = [item.sequence for item in occurrences]
    elif target is not None:
        occurrences = [
            change.value
            for change in proposal.occurrence_changes
            if change.operation == ObjectOperation.ADD and change.value is not None
        ]
        if all(item.sequence is not None for item in occurrences):
            return
        sequences = resulting_occurrence_sequences(target, proposal.occurrence_changes)
    else:
        return

    unnumbered = [item for item in occurrences if item.sequence is None]
    if not unnumbered:
        return
    minimum, maximum = connection.ops.integer_field_range("PositiveSmallIntegerField")
    reserved = {value for value in sequences if value is not None and minimum <= value <= maximum}
    start = 1 if proposal.add_event is not None else max(reserved, default=0) + 1
    # Keep existing numbers at the storage limit and use earlier free slots if needed.
    available = (
        number
        for number in chain(range(start, maximum + 1), range(minimum, start))
        if number not in reserved
    )
    for item in unnumbered:
        item.sequence = next(available, None)
