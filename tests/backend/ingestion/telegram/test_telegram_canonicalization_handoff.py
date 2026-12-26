import json
import logging
from dataclasses import replace
from unittest.mock import Mock

import pytest
from events.models import Event
from ingestion.candidates.service import update_event_candidate
from ingestion.canonicalization.worker import CanonicalizationWorkerRuntime
from ingestion.contracts import (
    CanonicalizationAction,
    CanonicalizationDecision,
    CanonicalOccurrenceChange,
    CanonicalRegistrationValue,
    ObjectOperation,
    OccurrenceField,
)
from ingestion.errors import ModelTimeoutError
from ingestion.jobs.service import claim_job, enqueue_sources
from ingestion.models import (
    CandidateStatus,
    EventCandidate,
    IngestionJob,
    IngestionTrigger,
    JobStatus,
    ModelInvocation,
)
from ingestion.pipelines.telegram.pipeline import TelegramTextPipeline
from ingestion.raw_storage import LocalRawContentStorage
from ingestion.reference_data import build_candidate_reference_data
from sources.models import SourceRepresentation

from tests.backend.ingestion.canonicalization.canonicalization_test_support import (
    complete_payload,
    empty_occurrence_value,
    make_candidate,
    update_description_proposal,
)

from .telegram_job_test_support import (
    BusinessIssueModels,
    ConcurrentEventEditModels,
    FakeFetcher,
    FakeModels,
    fixture_messages,
    make_source,
)

pytestmark = pytest.mark.django_db


def test_proposal_for_an_unknown_session_is_rejected_and_worker_advances(tmp_path):
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:3]), models=models, storage=storage
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    first = runtime.run_next_candidate()
    event = first.canonicalization_plan.target_event
    proposal = update_description_proposal(event.pk, "Should never be applied")
    proposal.occurrence_changes = [
        CanonicalOccurrenceChange(
            operation=ObjectOperation.UPDATE,
            id=event.occurrences.get().pk + 1000,
            changed_fields=[OccurrenceField.LABEL],
            value=empty_occurrence_value(label="Unknown session"),
        )
    ]
    original_decide = models.decide
    models.decide = Mock(return_value=models._result(proposal))
    rejected = runtime.run_next_candidate()
    rejected.refresh_from_db()
    assert rejected.canonicalization_plan.status == "REJECTED"
    assert rejected.status == CandidateStatus.PROCESSED
    assert rejected.canonicalization_plan.model_invocation.status == "SUCCEEDED"
    models.decide = original_decide
    following = runtime.run_next_candidate()
    assert following.canonicalization_plan.status == "APPLIED"
    assert runtime.run_next_candidate() is None


def test_new_event_chosen_by_the_model_is_built_from_the_candidate(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]), models=models, storage=storage
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    first = runtime.run_next_candidate().canonicalization_plan.target_event
    reasoning = "The post announces a separate edition."
    models.decide = Mock(
        return_value=models._result(
            CanonicalizationDecision(
                action=CanonicalizationAction.ADD,
                target_event_id=None,
                reasoning=reasoning,
                event_changes=[],
                classification_changes=[],
                organizer_changes=[],
                occurrence_changes=[],
                registration_changes=[],
            )
        )
    )

    candidate = runtime.run_next_candidate()

    plan = candidate.canonicalization_plan
    assert plan.status == "APPLIED", plan.validation_issues
    assert (plan.action, plan.model_invocation.status) == ("ADD", "SUCCEEDED")
    assert plan.generated_proposal["reasoning"] == reasoning
    assert plan.target_event != first
    payload = candidate.effective_payload
    assert plan.target_event.title == payload["title"]
    assert plan.target_event.description == (payload["description"] or "")
    assert plan.target_event.occurrences.count() == len(payload["occurrences"])


def test_canonicalization_worker_processes_ready_candidates_after_ingestion(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)

    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()),
        models=models,
        storage=storage,
    ).execute(job)
    job.refresh_from_db()
    assert job.status == JobStatus.SUCCEEDED
    assert EventCandidate.objects.filter(status=CandidateStatus.READY).count() == 12
    IngestionJob.objects.filter(pk=job.pk).update(attempt_count=7)

    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    processed = 0
    while runtime.run_next_candidate() is not None:
        processed += 1

    job.refresh_from_db()
    assert processed == 12
    assert EventCandidate.objects.filter(status=CandidateStatus.PROCESSED).count() == 12
    assert ModelInvocation.objects.filter(stage="CANONICALIZATION").count() == 11
    assert {
        invocation.attempt_number
        for invocation in ModelInvocation.objects.filter(stage="CANONICALIZATION")
    } == {1}
    assert models.canonicalization_contexts
    assert models.canonicalization_contexts[0]["raw_document"]["text"]
    assert job.status == JobStatus.SUCCEEDED


def _ingest(source, messages, *, models, storage) -> IngestionJob:
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    TelegramTextPipeline(fetcher=FakeFetcher(messages), models=models, storage=storage).execute(job)
    return job


def test_model_receives_linked_posts_in_publication_order_with_the_new_post_marked(
    tmp_path,
) -> None:
    source = make_source()
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    first, older, middle, latest = fixture_messages()[:4]

    _ingest(source, [first, middle, latest], models=models, storage=storage)
    event = runtime.run_next_candidate().canonicalization_plan.target_event
    link_only = models.decide
    models.decide = Mock(
        return_value=models._result(update_description_proposal(event.pk, "Bring a laptop."))
    )
    runtime.run_next_candidate()
    models.decide = link_only
    runtime.run_next_candidate()
    _ingest(source, [older], models=models, storage=storage)
    runtime.run_next_candidate()

    context = models.canonicalization_contexts[-1]
    history = context["possible_matches"][0]["post_history"]
    assert context["raw_document"]["message_id"] == older.message_id
    assert [post["published_at"] for post in history] == [
        message.published_at.isoformat() for message in (first, older, middle, latest)
    ]
    assert history[1] == {"published_at": older.published_at.isoformat(), "is_new_post": True}
    assert not any("is_earlier_version" in post for post in history)
    assert [history[index]["text"] for index in (0, 2, 3)] == [
        first.text,
        middle.text,
        latest.text,
    ]


def test_model_is_told_which_other_items_the_post_holds(tmp_path) -> None:
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    _ingest(make_source(), fixture_messages()[:2], models=models, storage=storage)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    runtime.run_next_candidate()
    pending = EventCandidate.objects.get(status=CandidateStatus.READY)
    EventCandidate.objects.create(
        extraction_run=pending.extraction_run,
        source_representation=pending.source_representation,
        candidate_index=1,
        schema_version=pending.schema_version,
        extracted_payload=pending.extracted_payload,
        effective_payload=pending.effective_payload,
        title="Committee recruitment",
        status=CandidateStatus.BLOCKED,
    )

    runtime.run_next_candidate()

    context = models.canonicalization_contexts[-1]
    assert context["event_candidate"]["id"] == pending.pk
    assert context["other_items_in_post"] == ["Committee recruitment"]


def test_long_post_history_keeps_the_first_and_most_recent_posts(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("ingestion.canonicalization.decisions.context.HISTORY_POST_LIMIT", 2)
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    messages = fixture_messages()[:5]
    _ingest(make_source(), messages, models=models, storage=storage)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    while runtime.run_next_candidate() is not None:
        pass

    history = models.canonicalization_contexts[-1]["possible_matches"][0]["post_history"]
    assert [post["published_at"] for post in history] == [
        messages[index].published_at.isoformat() for index in (0, 3, 4)
    ]


def test_post_history_marks_the_earlier_version_of_an_edited_post(tmp_path) -> None:
    source = make_source()
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    original, other = fixture_messages()[:2]
    _ingest(source, [original, other], models=models, storage=storage)
    while runtime.run_next_candidate() is not None:
        pass
    edited = replace(original, text="The venue has moved.", content_hash="e" * 64)
    _ingest(source, [edited], models=models, storage=storage)
    runtime.run_next_candidate()

    history = models.canonicalization_contexts[-1]["possible_matches"][0]["post_history"]
    assert [post.get("text") for post in history] == [original.text, None, other.text]
    assert [post.get("is_earlier_version", False) for post in history] == [True, False, False]


def test_worker_follows_publication_order_instead_of_extraction_order(tmp_path) -> None:
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    _ingest(make_source(), fixture_messages()[:3], models=models, storage=storage)
    for identity, hour in (("1", 9), ("2", 7), ("3", 8)):
        representation = SourceRepresentation.objects.get(external_identifier=identity)
        representation.published_at = representation.published_at.replace(hour=hour)
        representation.save(update_fields=("published_at",))
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)

    processed = [
        runtime.run_next_candidate().source_representation.external_identifier for _ in range(3)
    ]

    assert processed == ["2", "3", "1"]


@pytest.mark.parametrize("unfinished", [JobStatus.RUNNING, JobStatus.QUEUED])
def test_worker_waits_for_the_ingestion_job_that_is_still_producing_candidates(
    tmp_path, unfinished
) -> None:
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    job = _ingest(make_source(), fixture_messages()[:1], models=models, storage=storage)
    unrelated_payload = complete_payload()
    unrelated_payload.title = "Chess tournament"
    unrelated = make_candidate(unrelated_payload)
    IngestionJob.objects.filter(pk=job.pk).update(status=unfinished)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)

    assert runtime.run_next_candidate().pk == unrelated.pk
    assert runtime.run_next_candidate() is None

    IngestionJob.objects.filter(pk=job.pk).update(status=JobStatus.PARTIAL)
    assert runtime.run_next_candidate() is not None


def test_unexpected_canonicalization_failure_leaves_candidate_ready(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]),
        models=models,
        storage=storage,
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None
    candidate = EventCandidate.objects.get(
        candidate_index=0,
        extraction_run__raw_source_document__source_representation__external_identifier="2",
    )
    original_issues = [
        {
            "code": "SOURCE_AMBIGUITY",
            "path": "ambiguities",
            "message": "Preserve this candidate issue.",
            "severity": "WARNING",
            "blocks_canonicalization": False,
        }
    ]
    EventCandidate.objects.filter(pk=candidate.pk).update(validation_issues=original_issues)
    models.decide = Mock(side_effect=RuntimeError("unexpected canonicalization failure"))

    with pytest.raises(RuntimeError, match="unexpected canonicalization failure"):
        runtime.run_next_candidate()

    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.READY
    assert candidate.validation_issues == original_issues
    assert not hasattr(candidate, "canonicalization_plan")
    invocation = ModelInvocation.objects.get(stage="CANONICALIZATION")
    assert invocation.status == "FAILED"
    assert invocation.error_type == "RuntimeError"


def test_structured_output_validation_failure_is_retried_and_can_recover(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]),
        models=models,
        storage=storage,
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None
    candidate = EventCandidate.objects.get(
        candidate_index=0,
        extraction_run__raw_source_document__source_representation__external_identifier="2",
    )
    original_decide = models.decide
    call_count = 0

    def flaky_decide(context):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            _raise_invalid_canonical_time()
        return original_decide(context)

    models.decide = Mock(side_effect=flaky_decide)

    assert runtime.run_next_candidate() is not None

    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.PROCESSED
    invocations = list(
        ModelInvocation.objects.filter(stage="CANONICALIZATION", batch_index=candidate.pk).order_by(
            "attempt_number"
        )
    )
    assert [item.attempt_number for item in invocations] == [1, 2, 3]
    assert [item.status for item in invocations] == ["FAILED", "FAILED", "SUCCEEDED"]
    assert [item.error_type for item in invocations] == ["ValidationError", "ValidationError", ""]


def test_canonicalization_timeout_creates_review_plan_and_advances_queue(
    tmp_path, monkeypatch, caplog
) -> None:
    monkeypatch.setattr(logging.getLogger("ingestion"), "propagate", True)
    caplog.set_level(logging.INFO, logger="ingestion")
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:3]), models=models, storage=storage
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None  # First candidate needs no model.
    candidate = EventCandidate.objects.get(
        extraction_run__raw_source_document__source_representation__external_identifier="2"
    )
    original_payload = candidate.effective_payload
    original_issues = candidate.validation_issues
    original_decide = models.decide
    models.decide = Mock(side_effect=ModelTimeoutError("Request timed out."))
    events_before = Event.objects.count()

    assert runtime.run_next_candidate().pk == candidate.pk

    candidate.refresh_from_db()
    plan = candidate.canonicalization_plan
    assert candidate.status == CandidateStatus.PROCESSED
    assert candidate.effective_payload == original_payload
    assert candidate.validation_issues == original_issues
    assert plan.status == "REVIEW_REQUIRED"
    assert plan.generated_proposal == {}
    assert "timed out" in plan.application_error
    assert plan.model_invocation.error_type == "ModelTimeoutError"
    assert plan.model_invocation.status == "FAILED"
    assert (
        ModelInvocation.objects.filter(stage="CANONICALIZATION", batch_index=candidate.pk).count()
        == 1
    )
    models.decide.assert_called_once()  # SDK retry budget is inside the provider, not this loop.
    assert Event.objects.count() == events_before

    models.decide = original_decide
    next_candidate = runtime.run_next_candidate()
    assert next_candidate is not None
    assert next_candidate.pk != candidate.pk
    assert runtime.run_next_candidate() is None
    assert candidate.canonicalization_plan.pk == plan.pk
    job.refresh_from_db()
    assert job.status == JobStatus.SUCCEEDED
    events = [json.loads(record.message) for record in caplog.records if record.name == "ingestion"]
    names = {item["event"] for item in events}
    assert {
        "canonicalization.matching.started",
        "canonicalization.context.finished",
        "canonicalization.model_attempt.failed",
        "canonicalization.proposal_validation.finished",
        "canonicalization.application.finished",
        "canonicalization.plan_finished",
        "canonicalization.timeout_review",
    } <= names
    timeout_log = next(
        item for item in events if item["event"] == "canonicalization.timeout_review"
    )
    assert timeout_log["candidate_id"] == candidate.pk
    assert timeout_log["plan_id"] == plan.pk
    assert timeout_log["continuing"] is True


def test_exhausted_structured_output_retries_create_review_required_plan(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]),
        models=models,
        storage=storage,
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None
    candidate = EventCandidate.objects.get(
        candidate_index=0,
        extraction_run__raw_source_document__source_representation__external_identifier="2",
    )
    models.decide = Mock(side_effect=lambda _context: _raise_invalid_canonical_time())

    assert runtime.run_next_candidate() is not None

    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.PROCESSED
    assert candidate.canonicalization_plan.status == "REVIEW_REQUIRED"
    assert "Canonicalization model failed" in candidate.canonicalization_plan.application_error
    invocations = list(
        ModelInvocation.objects.filter(stage="CANONICALIZATION", batch_index=candidate.pk).order_by(
            "attempt_number"
        )
    )
    assert len(invocations) == 3
    assert [item.attempt_number for item in invocations] == [1, 2, 3]
    assert {item.status for item in invocations} == {"FAILED"}
    assert {item.error_type for item in invocations} == {"ValidationError"}


def test_pre_invocation_canonicalization_failure_propagates_and_leaves_candidate_ready(
    tmp_path,
) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = FakeModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]),
        models=models,
        storage=storage,
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None
    candidate = EventCandidate.objects.get(
        candidate_index=0,
        extraction_run__raw_source_document__source_representation__external_identifier="2",
    )
    broken_storage = Mock()
    broken_storage.load.side_effect = OSError("raw evidence unavailable")
    runtime = CanonicalizationWorkerRuntime(
        decision_provider=models,
        storage=broken_storage,
    )

    with pytest.raises(OSError, match="raw evidence unavailable"):
        runtime.run_next_candidate()

    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.READY
    assert not hasattr(candidate, "canonicalization_plan")
    assert ModelInvocation.objects.filter(stage="CANONICALIZATION").count() == 0


def test_worker_plan_uses_the_event_snapshot_seen_by_the_model(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = ConcurrentEventEditModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:2]),
        models=models,
        storage=storage,
    ).execute(job)
    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)

    assert runtime.run_next_candidate() is not None
    assert runtime.run_next_candidate() is not None

    second = EventCandidate.objects.get(
        extraction_run__raw_source_document__source_representation__external_identifier="2"
    )
    plan = second.canonicalization_plan
    assert second.status == CandidateStatus.PROCESSED
    assert plan.status == "STALE"
    assert plan.application_error == "The target Event changed after this plan was generated."
    assert plan.target_event.description == "Owner edit made while the model was deciding."


def test_repaired_ready_candidate_is_eligible_for_the_worker(tmp_path) -> None:
    source = make_source()
    enqueue = enqueue_sources([source], trigger=IngestionTrigger.COMMAND)
    job = claim_job(enqueue.jobs[0].pk, "ingestion-worker")
    assert job is not None
    models = BusinessIssueModels()
    storage = LocalRawContentStorage(tmp_path)
    TelegramTextPipeline(
        fetcher=FakeFetcher(fixture_messages()[:1]),
        models=models,
        storage=storage,
    ).execute(job)
    candidate = EventCandidate.objects.get()
    assert candidate.status == CandidateStatus.BLOCKED

    repaired = (
        FakeModels()
        .extract(
            fixture_messages()[:1],
            reference_data=build_candidate_reference_data(),
        )
        .parsed.results[0]
        .events[0]
    )
    update_event_candidate(
        candidate.pk,
        expected_version=candidate.edit_version,
        effective_payload=repaired.model_dump(mode="json"),
        reviewer_notes="Approved repair",
        edited_by_id=None,
    )

    runtime = CanonicalizationWorkerRuntime(decision_provider=models, storage=storage)
    assert runtime.run_next_candidate() is not None
    candidate.refresh_from_db()
    assert candidate.status == CandidateStatus.PROCESSED
    assert Event.objects.count() == 1


def _raise_invalid_canonical_time() -> None:
    CanonicalRegistrationValue.model_validate(
        {
            "name": "Registration",
            "scope": "EVENT",
            "occurrence_id": None,
            "occurrence_client_ref": None,
            "url": None,
            "opens_date": None,
            "opens_time": None,
            "closes_date": "2026-08-18",
            "closes_time": "23:59:00Z",
            "instructions": None,
        }
    )
