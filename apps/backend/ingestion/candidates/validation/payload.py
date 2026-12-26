from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingestion.contracts import EventCandidatePayload
from ingestion.models import ValidationStatus

from .issues import IssueSeverity, add_issue, validate_optional_url
from .occurrences import validate_occurrence
from .registrations import validate_registration


@dataclass(frozen=True)
class CandidateValidation:
    status: str
    issues: list[dict[str, object]]


def validate_candidate(
    candidate: EventCandidatePayload,
    reference_data: dict[str, Any],
) -> CandidateValidation:
    issues: list[dict[str, object]] = []

    if not candidate.title or not candidate.title.strip():
        add_issue(
            issues,
            code="TITLE_MISSING",
            path="title",
            message="The source does not provide a usable event title.",
            severity=IssueSeverity.ERROR,
            blocks_canonicalization=True,
        )
    elif not _has_information_beyond_title(candidate):
        add_issue(
            issues,
            code="TITLE_ONLY",
            path="title",
            message="The candidate contains a title but no other useful event information.",
            severity=IssueSeverity.ERROR,
            blocks_canonicalization=True,
        )

    if not candidate.occurrences:
        add_issue(
            issues,
            code="OCCURRENCE_MISSING",
            path="occurrences",
            message="The source does not provide an event occurrence.",
            severity=IssueSeverity.WARNING,
            blocks_canonicalization=False,
        )

    occurrence_refs = [occurrence.local_ref for occurrence in candidate.occurrences]
    duplicate_refs = {ref for ref in occurrence_refs if occurrence_refs.count(ref) > 1}
    for duplicate_ref in sorted(duplicate_refs):
        add_issue(
            issues,
            code="OCCURRENCE_REFERENCE_DUPLICATE",
            path="occurrences",
            message=f"Occurrence reference {duplicate_ref!r} is used more than once.",
            severity=IssueSeverity.ERROR,
            blocks_canonicalization=True,
        )

    supported_venue_ids = {
        int(item["id"])
        for item in reference_data.get("venues", [])
        if isinstance(item, dict) and isinstance(item.get("id"), int)
    }
    for index, occurrence in enumerate(candidate.occurrences):
        validate_occurrence(
            occurrence,
            index=index,
            supported_venue_ids=supported_venue_ids,
            issues=issues,
        )

    known_occurrence_refs = set(occurrence_refs)
    for index, registration in enumerate(candidate.registrations):
        validate_registration(
            registration,
            index=index,
            known_occurrence_refs=known_occurrence_refs,
            issues=issues,
        )

    classification_references = reference_data.get("classifications", {})
    for facet_name, codes in (
        ("categories", candidate.categories),
        ("topics", candidate.topics),
        ("perks", candidate.perks),
    ):
        entries = (
            classification_references.get(facet_name, [])
            if isinstance(classification_references, dict)
            else []
        )
        supported_codes = {
            str(item["code"])
            for item in entries
            if isinstance(item, dict) and isinstance(item.get("code"), str)
        }
        if unknown_codes := sorted(set(codes) - supported_codes):
            add_issue(
                issues,
                code="UNSUPPORTED_CLASSIFICATION_CODE",
                path=facet_name,
                message=f"Unsupported {facet_name} codes: {unknown_codes}.",
                severity=IssueSeverity.WARNING,
                blocks_canonicalization=False,
            )

    for index, organizer in enumerate(candidate.organizers):
        if not organizer.name or not organizer.name.strip():
            add_issue(
                issues,
                code="ORGANIZER_NAME_MISSING",
                path=f"organizers.{index}.name",
                message="An organizer entry has no usable name.",
                severity=IssueSeverity.ERROR,
                blocks_canonicalization=False,
            )

    validate_optional_url(
        candidate.source_url,
        path="source_url",
        code="SOURCE_URL_INVALID",
        issues=issues,
        blocks_canonicalization=False,
    )

    if candidate.ambiguities:
        add_issue(
            issues,
            code="SOURCE_AMBIGUITY",
            path="ambiguities",
            message="The extracted source facts contain an explicit ambiguity.",
            severity=IssueSeverity.WARNING,
            blocks_canonicalization=False,
        )

    status = ValidationStatus.REVIEW_REQUIRED if issues else ValidationStatus.READY
    return CandidateValidation(status=status, issues=issues)


def _has_information_beyond_title(candidate: EventCandidatePayload) -> bool:
    # Categories do not count: nearly every candidate has one, whatever its source says.
    texts = (candidate.description, candidate.notes, candidate.audience_notes, candidate.price)
    return any(text and text.strip() for text in texts) or any(
        (
            candidate.occurrences,
            candidate.organizers,
            candidate.registrations,
            candidate.topics,
            candidate.perks,
        )
    )
