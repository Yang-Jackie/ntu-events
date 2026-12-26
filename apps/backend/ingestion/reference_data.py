from __future__ import annotations

import hashlib
import json
from typing import Any

from django.db.models import Prefetch
from events.models import EventCategory, EventPerk, EventTopic
from organizers.models import Organizer
from venues.models import VenueAlias, reviewed_venues

# How both models choose from the venue and organizer lists built below.
VENUE_RULE = """For each physical location, choose the most specific listed venue that the wording
supports, even when the wording differs from a listed name or alias. If the source clearly names a
building but its room or space is not listed, use that building's own venue: "Hall 11 Reading Room"
becomes Hall 11 when no such room is listed. Do not infer a building from the channel, from vague
wording such as "on campus", or from a landmark in wording such as "near", "beside", or "opposite".
Never substitute a similarly named room in another building. When nothing fits, leave the venue IDs
empty. Always keep the complete source wording as the raw location, and quote a short, contiguous
passage from the source in venue_source_excerpt, or null if there is none."""

ORGANIZER_RULE = """Organizers are groups and organizations with a stated role that is useful to
readers, such as a host, partner, sponsor, or club coordinating team applications. Never list an
individual, email address, or @handle; a notable speaker belongs in the description. Describe the
actual role. Set is_primary on at most one organizer: the group that runs the event, never a
sponsor, partner, speaker, or exhibitor. Leave it false on all of them when that is unclear.
Give the name as written and a short, exact source_excerpt. Choose the listed organizer ID that the
wording supports in context, even when it differs from a listed name, and leave the ID null when
none fits. source_organizer_id is the channel's registered owner. When an original post says "we" or
"our" about running or coordinating the event, that owner has the role: use its ID, quote that
wording, and leave the name null if the post gives none. A forwarded post or the channel name alone
does not show that a group takes part."""


def build_candidate_reference_data() -> dict[str, Any]:
    return {
        "classifications": {
            "categories": _classification_values(EventCategory),
            "topics": _classification_values(EventTopic),
            "perks": _classification_values(EventPerk),
        },
        "venues": _venue_values(),
        "organizers": [
            {
                "id": organizer.pk,
                "name": organizer.name,
                "organization_type": organizer.organization_type,
                "school_or_unit": organizer.school_or_unit,
                "aliases": sorted(alias.name for alias in organizer.aliases.all()),
            }
            for organizer in Organizer.objects.prefetch_related("aliases").order_by("pk")
        ],
    }


def canonical_json(value: Any) -> str:
    # The single canonical serialization of reference data. Both the hash below and
    # the extraction prompt use it, so reference_data_hash always identifies the exact
    # bytes sent to the provider and the cached prompt prefix stays byte-stable.
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def candidate_reference_data_hash(reference_data: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(reference_data).encode("utf-8")).hexdigest()


def _classification_values(model) -> list[dict[str, Any]]:
    return list(
        model.objects.filter(is_active=True)
        .order_by("sort_order", "code")
        .values("code", "label", "description")
    )


def _venue_values() -> list[dict[str, Any]]:
    verified_aliases = VenueAlias.objects.filter(is_verified=True).order_by("normalized_alias")
    venues = (
        reviewed_venues()
        .select_related("building")
        .prefetch_related(Prefetch("aliases", queryset=verified_aliases))
        .order_by("pk")
    )
    return [
        {
            "id": venue.pk,
            "code": venue.code,
            "name": venue.name,
            "building_code": venue.building.code if venue.building else None,
            "building_name": venue.building.name if venue.building else None,
            "level_code": venue.level_code or None,
            "room_code": venue.room_code or None,
            "aliases": [alias.alias for alias in venue.aliases.all()],
        }
        for venue in venues
    ]
