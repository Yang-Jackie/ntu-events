from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.contrib.gis.geos import Polygon
from django.db.models import Exists, F, OuterRef, Prefetch, Q, QuerySet, Subquery
from django.utils import timezone

from events.models import (
    Event,
    EventOccurrence,
    EventOrganizer,
    EventSourceLink,
    OccurrenceStatus,
    OccurrenceVenue,
    PublicationStatus,
    Registration,
    RegistrationStatus,
)

UNDATED_EVENT_LIFETIME = timedelta(days=30)


def _occurrence_queryset(filters: dict[str, Any]) -> QuerySet[EventOccurrence]:
    queryset = EventOccurrence.objects.all()
    if date_from := filters.get("date_from"):
        queryset = queryset.filter(
            Q(end_date__gte=date_from) | Q(end_date__isnull=True, start_date__gte=date_from)
        )
    if date_to := filters.get("date_to"):
        queryset = queryset.filter(start_date__lte=date_to)
    if attendance_mode := filters.get("attendance_mode"):
        queryset = queryset.filter(attendance_mode=attendance_mode)
    if building_id := filters.get("building"):
        queryset = queryset.filter(venues__building_id=building_id)
    if bbox := filters.get("bbox"):
        bounds = Polygon.from_bbox(bbox)
        bounds.srid = 4326
        queryset = queryset.filter(
            Q(venues__map_point__within=bounds)
            | Q(venues__map_point__isnull=True, venues__building__map_point__within=bounds)
        )
    return queryset.distinct()


def _occurrence_prefetch(queryset: QuerySet[EventOccurrence], *, detailed: bool) -> Prefetch:
    queryset = queryset.prefetch_related(
        Prefetch(
            "occurrencevenue_set",
            queryset=OccurrenceVenue.objects.select_related("venue__building"),
        ),
        "registrations",
    ).order_by("start_date", "start_time", "sequence", "pk")
    return Prefetch(
        "occurrences", queryset=queryset, to_attr=None if detailed else "api_occurrences"
    )


def _event_relations(queryset: QuerySet[Event]) -> QuerySet[Event]:
    return queryset.prefetch_related(
        "categories",
        "topics",
        "perks",
        "registrations",
        Prefetch(
            "eventorganizer_set",
            queryset=EventOrganizer.objects.select_related("organizer"),
        ),
    )


def _open_registrations() -> QuerySet[Registration]:
    """Select sign-ups that nothing we know of has closed yet."""
    now = timezone.localtime()
    today, current_time = now.date(), now.time()
    has_opened = (
        Q(opens_date__isnull=True)
        | Q(opens_date__lt=today)
        | (Q(opens_date=today) & (Q(opens_time__isnull=True) | Q(opens_time__lte=current_time)))
    )
    before_deadline = Q(closes_date__gt=today) | (
        Q(closes_date=today) & (Q(closes_time__isnull=True) | Q(closes_time__gte=current_time))
    )
    sessions = EventOccurrence.objects.filter(
        Q(pk=OuterRef("occurrence_id")) | Q(event_id=OuterRef("event_id"))
    )
    has_upcoming_session = Exists(
        sessions.exclude(occurrence_status=OccurrenceStatus.CANCELLED).filter(
            Q(start_date__gt=today)
            | (Q(start_date=today) & (Q(start_time__isnull=True) | Q(start_time__gt=current_time)))
        )
    )
    without_deadline = Q(closes_date__isnull=True) & (has_upcoming_session | ~Exists(sessions))
    return Registration.objects.filter(
        has_opened & (before_deadline | without_deadline),
        status__in=(RegistrationStatus.UNKNOWN, RegistrationStatus.OPEN),
    )


def _is_stale_without_dates() -> Q:
    """Match an Event with no session or deadline whose latest post is too old to trust."""
    posts = EventSourceLink.objects.filter(
        event=OuterRef("pk"), source_representation__published_at__isnull=False
    )
    cutoff = timezone.now() - UNDATED_EVENT_LIFETIME
    return (
        ~Exists(EventOccurrence.objects.filter(event=OuterRef("pk")))
        & ~Exists(Registration.objects.filter(event=OuterRef("pk"), closes_date__isnull=False))
        & Exists(posts)
        & ~Exists(posts.filter(source_representation__published_at__gte=cutoff))
    )


def event_list_queryset(filters: dict[str, Any]) -> QuerySet[Event]:
    matching_occurrences = _occurrence_queryset(filters)

    queryset = Event.objects.filter(publication_status=PublicationStatus.PUBLISHED).exclude(
        _is_stale_without_dates()
    )
    if search := filters.get("q"):
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(notes__icontains=search)
            | Q(audience_notes__icontains=search)
            | Q(eventorganizer__raw_name__icontains=search)
            | Q(eventorganizer__organizer__name__icontains=search)
            | Q(eventorganizer__organizer__aliases__name__icontains=search)
        )
    for parameter, relation in (
        ("category", "categories"),
        ("topic", "topics"),
        ("perk", "perks"),
    ):
        if code := filters.get(parameter):
            queryset = queryset.filter(**{f"{relation}__code": code})

    if filters.get("registration_open"):
        open_registrations = _open_registrations().values("pk")
        queryset = queryset.filter(
            Q(registrations__in=open_registrations)
            | Q(occurrences__registrations__in=open_registrations)
        )

    occurrence_filters = ("date_from", "date_to", "attendance_mode", "building", "bbox")
    if any(parameter in filters for parameter in occurrence_filters):
        queryset = queryset.filter(occurrences__pk__in=matching_occurrences.values("pk"))

    descending = filters["ordering"] == "-start_date"
    ordered_occurrences = matching_occurrences.filter(event_id=OuterRef("pk")).order_by(
        "-start_date" if descending else "start_date",
        "-start_time" if descending else "start_time",
        "-sequence" if descending else "sequence",
        "-pk" if descending else "pk",
    )
    queryset = queryset.annotate(
        api_order_date=Subquery(ordered_occurrences.values("start_date")[:1]),
        api_order_time=Subquery(ordered_occurrences.values("start_time")[:1]),
    )
    direction = "desc" if descending else "asc"
    queryset = queryset.order_by(
        getattr(F("api_order_date"), direction)(nulls_last=True),
        getattr(F("api_order_time"), direction)(nulls_last=True),
        "title",
        "pk",
    ).distinct()
    queryset = _event_relations(queryset)
    return queryset.prefetch_related(_occurrence_prefetch(matching_occurrences, detailed=False))


def event_detail_queryset() -> QuerySet[Event]:
    occurrences = _occurrence_queryset({})
    queryset = Event.objects.filter(publication_status=PublicationStatus.PUBLISHED)
    return _event_relations(queryset).prefetch_related(
        _occurrence_prefetch(occurrences, detailed=True),
        Prefetch(
            "source_links",
            queryset=EventSourceLink.objects.select_related("source_representation__source"),
        ),
    )
