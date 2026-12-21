"""Prepare and validate occurrence ordering for canonicalization plans."""

from itertools import chain

from django.db import connection

from ingestion.contracts import ObjectOperation, OccurrenceField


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
