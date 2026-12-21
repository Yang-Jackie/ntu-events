"""Prepare canonicalization decisions and retain matching/model evidence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from django.db.models import Max
from django.utils import timezone
from pydantic import ValidationError

from ingestion.canonicalization.decisions.context import (
    build_canonicalization_context,
    match_record,
)
from ingestion.canonicalization.decisions.matching import (
    checked_candidate_ids,
    refresh_candidate_matches,
)
from ingestion.canonicalization.decisions.projection import (
    automatic_add_proposal,
    omitted_classification_flags,
)
from ingestion.canonicalization.decisions.provider import (
    CANONICALIZATION_PROMPT_VERSION,
    CanonicalizationDecisionProvider,
)
from ingestion.canonicalization.snapshots import event_snapshot_payload_hash
from ingestion.contracts import (
    CANONICALIZATION_OUTPUT_SCHEMA_VERSION,
    CanonicalizationProposal,
    EventCandidatePayload,
)
from ingestion.errors import ModelTimeoutError
from ingestion.model_invocations import record_model_invocation
from ingestion.model_outputs import ModelOutputError
from ingestion.models import (
    CandidateMatch,
    EventCandidate,
    IngestionJob,
    ModelInvocation,
    ModelInvocationStage,
)
from ingestion.observability import log_context, log_event, logged_phase, usage_fields
from ingestion.raw_storage import RawContentStorage
from ingestion.reference_data import candidate_reference_data_hash

MAX_CANONICALIZATION_MODEL_ATTEMPTS = 3


@dataclass(frozen=True)
class DecisionResult:
    proposal: CanonicalizationProposal | dict[str, Any] | None
    matches: list[CandidateMatch]
    match_snapshot: list[dict[str, Any]]
    model_invocation_id: int | None = None
    target_snapshot_hashes: dict[int, str] = field(default_factory=dict)
    error: Exception | None = None
    raw_document: dict[str, Any] | None = None
    domain_flags: list[dict[str, Any]] = field(default_factory=list)

    @property
    def failure_event(self) -> str:
        return (
            "canonicalization.timeout_review"
            if isinstance(self.error, ModelTimeoutError)
            else "canonicalization.output_failure_review"
        )


def prepare_decision(
    candidate: EventCandidate,
    payload: EventCandidatePayload,
    *,
    proposal: CanonicalizationProposal | dict[str, Any] | None = None,
    matches: list[CandidateMatch] | None = None,
    match_snapshot: list[dict[str, Any]] | None = None,
    model_invocation_id: int | None = None,
    target_snapshot_hashes: dict[int, str] | None = None,
    raw_document: dict[str, Any] | None = None,
) -> DecisionResult:
    """Complete deterministic evidence and the no-match ADD under the workflow lock."""
    if matches is None:
        checked_ids = checked_candidate_ids(candidate, payload, raw_document)
        matches = refresh_candidate_matches(candidate, payload, checked_ids=checked_ids)
    snapshot = (
        [match_record(match) for match in matches] if match_snapshot is None else match_snapshot
    )
    domain_flags = []
    if proposal is None and not matches:
        proposal = automatic_add_proposal(payload)
        domain_flags = omitted_classification_flags(payload, proposal)
    return DecisionResult(
        proposal=proposal,
        matches=matches,
        match_snapshot=snapshot,
        model_invocation_id=model_invocation_id,
        target_snapshot_hashes=target_snapshot_hashes or {},
        domain_flags=domain_flags,
    )


def decide_candidate(
    candidate: EventCandidate,
    payload: EventCandidatePayload,
    *,
    decision_provider: CanonicalizationDecisionProvider,
    storage: RawContentStorage,
) -> DecisionResult:
    """Match and obtain a proposal without creating a plan or changing an Event."""
    raw_document = _load_raw_document(candidate, storage) if payload.organizers else None
    checked_ids = checked_candidate_ids(candidate, payload, raw_document)
    with logged_phase("canonicalization.matching"):
        matches = refresh_candidate_matches(candidate, payload, checked_ids=checked_ids)
        match_snapshot = [match_record(match) for match in matches]
    log_event("canonicalization.matches", match_count=len(matches))
    if not matches:
        if raw_document is None and any(
            item.start_date and (item.raw_location or item.suggested_venue_ids)
            for item in payload.occurrences
        ):
            raw_document = _load_raw_document(candidate, storage)
        log_event("canonicalization.model_bypassed", reason="no_matches")
        return DecisionResult(
            proposal=None, matches=matches, match_snapshot=match_snapshot, raw_document=raw_document
        )

    with logged_phase("canonicalization.context"):
        if raw_document is None:
            raw_document = _load_raw_document(candidate, storage)
        context = build_canonicalization_context(
            candidate,
            payload,
            raw_document=raw_document,
            match_snapshot=match_snapshot,
            checked_organizer_ids=checked_ids[0],
            checked_venue_ids=checked_ids[1],
        )
    result = None
    error: Exception | None = None
    serialized_context = json.dumps(
        context,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    job = _originating_job(candidate)
    invocation: ModelInvocation
    while True:
        attempt_number = _next_canonicalization_attempt(job, candidate.pk)
        started_at = timezone.now()
        result = None
        error = None
        try:
            with (
                log_context(job_id=job.pk, model_attempt=attempt_number),
                logged_phase("canonicalization.model_attempt"),
            ):
                result = decision_provider.decide(context)
        except Exception as exc:
            error = exc
        completed_at = timezone.now()

        invocation = record_model_invocation(
            job=job,
            stage=ModelInvocationStage.CANONICALIZATION,
            model_name=decision_provider.model_name,
            prompt_version=CANONICALIZATION_PROMPT_VERSION,
            schema_version=CANONICALIZATION_OUTPUT_SCHEMA_VERSION,
            batch_index=candidate.pk,
            attempt_number=attempt_number,
            started_at=started_at,
            completed_at=completed_at,
            input_hash=hashlib.sha256(serialized_context.encode("utf-8")).hexdigest(),
            reference_data_hash=candidate_reference_data_hash(context["catalog"]),
            reference_data_snapshot=context["catalog"],
            storage=storage,
            result=result,
            error=error,
        )
        log_event(
            "canonicalization.invocation_recorded",
            job_id=job.pk,
            model_attempt=attempt_number,
            invocation_id=invocation.pk,
            status=invocation.status,
            error_type=invocation.error_type or None,
            response_id=invocation.response_identifier or None,
            **usage_fields(invocation.token_usage),
        )
        if error is None:
            break
        if isinstance(error, ModelTimeoutError):
            break
        if not isinstance(error, (ModelOutputError, ValidationError)):
            raise error
        if invocation.attempt_number >= MAX_CANONICALIZATION_MODEL_ATTEMPTS:
            break
        log_event("canonicalization.output_retry", next_model_attempt=attempt_number + 1)

    return DecisionResult(
        proposal=result.parsed if result else None,
        matches=matches,
        match_snapshot=match_snapshot,
        model_invocation_id=invocation.pk,
        target_snapshot_hashes={
            record["event_id"]: event_snapshot_payload_hash(record["event"])
            for record in match_snapshot
        },
        error=error,
        raw_document=raw_document,
    )


def _load_raw_document(
    candidate: EventCandidate,
    storage: RawContentStorage,
) -> dict[str, Any]:
    storage_key = candidate.extraction_run.raw_source_document.storage_key
    payload = json.loads(storage.load(storage_key))
    if not isinstance(payload, dict):
        raise ValueError(f"Raw document {storage_key!r} must contain a JSON object")
    return payload


def _originating_job(candidate: EventCandidate) -> IngestionJob:
    invocation = candidate.extraction_run.model_invocation
    if invocation is not None:
        return invocation.job
    job = candidate.extraction_run.raw_source_document.ingestion_job
    if job is None:
        raise RuntimeError(
            f"Candidate {candidate.pk} has no originating ingestion job for model provenance"
        )
    return job


def _next_canonicalization_attempt(job: IngestionJob, candidate_id: int) -> int:
    latest = ModelInvocation.objects.filter(
        job=job,
        stage=ModelInvocationStage.CANONICALIZATION,
        batch_index=candidate_id,
    ).aggregate(latest=Max("attempt_number"))["latest"]
    return (latest or 0) + 1
