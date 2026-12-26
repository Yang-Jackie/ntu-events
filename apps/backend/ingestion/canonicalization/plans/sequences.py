"""Prepare newly added occurrences for canonicalization plans."""

from itertools import chain
from typing import Any

from django.db import connection

from ingestion.contracts import ObjectOperation, OccurrenceField, RegistrationScope


def omit_undated_occurrence_additions(proposal) -> list[dict[str, Any]]:
    """Remove new occurrences without a start date, and keep their registrations on the Event.

    A source can name a session without dating it. Canonical occurrences require
    a start date, so the session is flagged for review instead of rejecting the
    rest of the plan. Flag paths refer to the unchanged generated proposal.
    """
    flags: list[dict[str, Any]] = []
    omitted: set[str | None] = set()
    kept: set[str | None] = set()

    def keep_occurrence(path: str, value) -> bool:
        if value.start_date is not None:
            kept.add(value.client_ref)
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

    registrations = [change.value for change in proposal.registration_changes if change.value]
    if proposal.add_event is not None:
        registrations += proposal.add_event.registrations
    for value in registrations:
        if (
            value.scope == RegistrationScope.OCCURRENCE
            and value.occurrence_client_ref in omitted - kept - {None}
        ):
            value.scope = RegistrationScope.EVENT
            value.occurrence_client_ref = None
    return flags


def resulting_occurrence_sequences(event, changes) -> list[int | None]:
    existing = dict(event.occurrences.values_list("pk", "sequence"))
    additions = []
    for change in changes:
        if change.operation == ObjectOperation.REMOVE:
            existing.pop(change.id, None)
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
            if change.operation == ObjectOperation.ADD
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
