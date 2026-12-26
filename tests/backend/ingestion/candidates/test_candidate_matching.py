from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from events.models import Event
from ingestion.canonicalization.decisions.matching import (
    _date_similarity,
    checked_candidate_ids,
    normalize_match_url,
    refresh_candidate_matches,
)
from ingestion.canonicalization.workflow import canonicalize_candidate
from ingestion.contracts import (
    AttendanceMode,
    CandidateOrganizer,
    CandidateRegistration,
    EventCandidatePayload,
    ObservationType,
    RegistrationScope,
)
from ingestion.models import CandidateMatch, CanonicalizationPlanStatus
from organizers.models import Organizer
from venues.models import Venue, VenueType

from tests.backend.ingestion.canonicalization.canonicalization_test_support import (
    canonicalize_new_candidate,
    complete_payload,
    make_candidate,
)

pytestmark = pytest.mark.django_db


def test_match_without_a_decision_creates_a_review_required_plan() -> None:
    first = canonicalize_new_candidate(make_candidate(complete_payload(), identity="message-1"))
    event = first.canonicalization_plan.target_event
    second = canonicalize_new_candidate(make_candidate(complete_payload(), identity="message-2"))

    plan = second.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.REVIEW_REQUIRED
    assert plan.action == ""
    assert CandidateMatch.objects.get(event_candidate=second).event == event
    assert Event.objects.count() == 1


def test_sparse_follow_up_title_is_matched_by_normalized_percentage() -> None:
    announcement = complete_payload()
    announcement.title = "Introduction to Git and GitHub"
    first = canonicalize_new_candidate(make_candidate(announcement, identity="message-88"))
    event = first.canonicalization_plan.target_event
    follow_up = EventCandidatePayload(
        title="Introduction to Git and GitHub — sign-up reminder",
        description="Please sign up for the workshop.",
        registrations=[
            CandidateRegistration(
                scope=RegistrationScope.EVENT,
                name="Sign-up form",
                url="https://forms.example/github-workshop",
            )
        ],
    )

    review = canonicalize_new_candidate(make_candidate(follow_up, identity="message-89"))

    match = CandidateMatch.objects.get(event_candidate=review)
    assert match.event == event
    assert match.score >= Decimal("0.3000")
    summary = match.signals[0]
    assert summary["kind"] == "MATCH_SUMMARY"
    assert summary["match_percentage"] >= 30
    assert "TITLE_SIMILARITY" in summary["evidence_signals"]
    plan = review.canonicalization_plan
    assert plan.status == CanonicalizationPlanStatus.REVIEW_REQUIRED
    assert plan.match_snapshot[0]["match_percentage"] >= 30
    assert "score" not in plan.match_snapshot[0]


def test_match_score_is_a_fixed_sum_without_an_available_field_denominator() -> None:
    Event.objects.create(
        slug="indexed-event",
        title="Indexed event",
        normalized_title="indexed event",
        description="Canonical description",
    )
    payload = EventCandidatePayload(
        title="Indexed event",
        description="Candidate description",
        registrations=[
            CandidateRegistration(
                scope=RegistrationScope.EVENT,
                url="https://forms.example/new-only",
            )
        ],
    )
    review = make_candidate(payload, identity="indexed-candidate")

    match = refresh_candidate_matches(review, payload)[0]

    assert Decimal(str(match.score)) == Decimal("0.6500")
    signals = {signal["kind"]: signal for signal in match.signals}
    assert signals["TITLE"]["contribution_percentage"] == 65
    assert signals["REGISTRATION_URL"]["contribution_percentage"] == 0
    assert signals["SOURCE"]["contribution_percentage"] == 0
    assert "comparable_weight_percentage" not in signals["MATCH_SUMMARY"]


def test_moderate_title_similarity_plus_same_date_qualifies_without_an_identity_gate() -> None:
    announcement = complete_payload()
    announcement.title = "Leather workshop — make your own leather card holder"
    first = canonicalize_new_candidate(make_candidate(announcement, identity="message-1"))
    event = first.canonicalization_plan.target_event
    reminder = complete_payload()
    reminder.title = "Leather Card Holder workshop — same-day reminder"
    candidate = make_candidate(reminder, identity="message-2")

    matches = refresh_candidate_matches(candidate, reminder)

    assert matches
    assert matches[0].event == event
    assert matches[0].score >= Decimal("0.3000")


def test_dates_at_least_120_days_apart_contribute_negative_twenty_points() -> None:
    assert _date_similarity({date(2026, 1, 1)}, {date(2026, 5, 1)}) == -2.0
    assert _date_similarity({date(2026, 1, 1)}, {date(2026, 4, 30)}) == 0.0


def test_registration_url_normalization_ignores_scheme_www_and_trailing_slash() -> None:
    assert normalize_match_url("http://www.example.com/register/") == normalize_match_url(
        "https://example.com/register"
    )


def test_link_without_a_scheme_finds_the_event_that_stored_it(monkeypatch) -> None:
    # Without title retrieval, only the shared link can find the Event.
    monkeypatch.setattr("ingestion.canonicalization.decisions.matching.TITLE_RETRIEVAL_LIMIT", 0)
    payload = complete_payload()
    payload.occurrences = []
    payload.registrations = [
        CandidateRegistration(scope=RegistrationScope.EVENT, name="Register", url="dlweek.com/join")
    ]
    review = canonicalize_new_candidate(make_candidate(payload, identity="announcement"))
    reminder = make_candidate(payload, identity="reminder")

    matches = refresh_candidate_matches(reminder, payload)

    assert [match.event for match in matches] == [review.canonicalization_plan.target_event]


def test_only_the_five_highest_percentage_matches_are_stored() -> None:
    for index in range(7):
        Event.objects.create(
            slug=f"indexed-event-{index}",
            title="Indexed event",
            normalized_title="indexed event",
            description=f"Canonical description {index}",
        )
    payload = EventCandidatePayload(
        title="Indexed event",
        description="Candidate description",
    )
    review = make_candidate(payload, identity="top-five")

    matches = refresh_candidate_matches(review, payload)

    assert len(matches) == 5
    assert [match.rank for match in matches] == [1, 2, 3, 4, 5]
    assert {Decimal(str(match.score)) for match in matches} == {Decimal("0.6500")}


def posted_event(title: str, posted_at: datetime, *, start_date: date | None = None) -> Event:
    payload = EventCandidatePayload(title=title, description="An announced event.")
    if start_date:
        payload.occurrences = complete_payload().occurrences
        payload.occurrences[0].start_date = start_date
    candidate = make_candidate(payload, identity=title)
    candidate.source_representation.published_at = posted_at
    candidate.source_representation.save(update_fields=["published_at"])
    return canonicalize_new_candidate(candidate).canonicalization_plan.target_event


def test_same_channel_and_date_shortlists_an_event_with_a_different_name() -> None:
    posted_at = datetime(2026, 10, 5, tzinfo=UTC)
    gala = posted_event("The Crimson Crown", posted_at, start_date=date(2026, 10, 16))
    posted_event("Robotics workshop", posted_at, start_date=date(2026, 10, 17))
    payload = complete_payload()
    payload.title = "Free keychains"
    payload.occurrences[0].start_date = date(2026, 10, 16)
    candidate = make_candidate(payload, identity="giveaway")

    match = refresh_candidate_matches(candidate, payload)[0]

    assert CandidateMatch.objects.get(event_candidate=candidate).event == gala
    assert match.score < Decimal("0.3000")
    assert "SOURCE_OCCURRENCE_DATE_EXACT" in match.signals[0]["retrieval_reasons"]


def test_follow_up_sees_the_latest_events_of_its_channel_in_the_last_two_weeks() -> None:
    now = datetime(2026, 10, 15, 10, tzinfo=UTC)
    posted_event("Older than two weeks", now - timedelta(days=15))
    posted_event("Fourth latest", now - timedelta(days=9))
    recent = {
        posted_event(title, now - timedelta(days=days)).pk
        for title, days in (("Linux session", 8), ("Quiz evening", 2), ("Movie screening", 1))
    }
    payload = EventCandidatePayload(
        title="HIT",
        description="TR102 is at South Spine level 1.",
        observation_type=ObservationType.EVENT_FOLLOW_UP,
    )
    candidate = make_candidate(payload, identity="follow-up")
    candidate.source_representation.published_at = now
    candidate.source_representation.save(update_fields=["published_at"])

    assert {match.event_id for match in refresh_candidate_matches(candidate, payload)} == recent
    candidate.observation_type = ObservationType.EVENT_ANNOUNCEMENT.value
    assert refresh_candidate_matches(candidate, payload) == []


def test_shortlisted_event_with_a_negative_score_is_stored_as_zero() -> None:
    now = datetime(2026, 10, 4, tzinfo=UTC)
    # The announcement gave the wrong year, which costs 20 points.
    festival = posted_event("Lantern night", now, start_date=date(2025, 10, 7))
    payload = complete_payload()
    payload.title = "Mooncakes"
    payload.observation_type = ObservationType.EVENT_FOLLOW_UP
    payload.occurrences[0].start_date = date(2026, 10, 7)
    candidate = make_candidate(payload, identity="follow-up")
    candidate.source_representation.published_at = now + timedelta(days=3)

    match = refresh_candidate_matches(candidate, payload)[0]

    assert (match.event, match.score) == (festival, 0)


def test_shared_organizer_venue_and_channel_alone_cannot_qualify_a_match() -> None:
    organizer = Organizer.objects.create(
        name="Shared organizer", normalized_name="shared organizer"
    )
    venue = Venue.objects.create(
        name="Shared venue",
        normalized_name="shared venue",
        venue_type=VenueType.OTHER,
        is_verified=True,
    )
    excerpt = "Hosted by Shared organizer at Shared venue."
    payloads = (
        ("robotics", "Robotics design workshop", date(2026, 9, 1)),
        ("garden", "Community garden planning", date(2026, 9, 10)),
    )
    candidates = []
    for identity, title, start_date in payloads:
        payload = complete_payload()
        payload.title = title
        payload.occurrences[0].start_date = start_date
        payload.organizers = [
            CandidateOrganizer(
                name=organizer.name,
                source_excerpt=excerpt,
                suggested_organizer_id=organizer.pk,
            )
        ]
        payload.occurrences[0].attendance_mode = AttendanceMode.IN_PERSON
        payload.occurrences[0].suggested_venue_ids = [venue.pk]
        payload.occurrences[0].raw_location = venue.name
        candidates.append((make_candidate(payload, identity=identity), payload))

    first, _ = candidates[0]
    raw_document = {"text": excerpt}
    plan = canonicalize_candidate(
        first.pk, expected_version=first.edit_version, raw_document=raw_document
    )
    review, unrelated = candidates[1]
    checked_ids = checked_candidate_ids(review, unrelated, raw_document)

    assert checked_ids == ({organizer.pk}, {venue.pk})
    assert plan.target_event.organizers.get() == organizer
    assert refresh_candidate_matches(review, unrelated, checked_ids=checked_ids) == []
    unrelated.occurrences[0].raw_location = "Near Shared venue"
    assert checked_candidate_ids(review, unrelated, {"text": "See you tomorrow."}) == (set(), set())
