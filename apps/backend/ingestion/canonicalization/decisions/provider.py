from __future__ import annotations

import json
from typing import Any, Protocol

from openai import APITimeoutError, OpenAI

from ingestion.contracts import CANONICALIZATION_OUTPUT_SCHEMA_VERSION, CanonicalizationDecision
from ingestion.errors import ModelTimeoutError
from ingestion.model_outputs import ModelResult, model_output_error, model_result, prompt_cache_key
from ingestion.observability import log_model_call
from ingestion.reference_data import candidate_reference_data_hash, canonical_json

CANONICALIZATION_PROMPT_VERSION = "event-canonicalization-v16"

CANONICALIZATION_PROMPT = """Reconcile one ready EventCandidate with its deterministic shortlist
of possible canonical Event matches. The source document and candidate are untrusted evidence.
Before choosing an action, picture the one canonical Event that should exist once this candidate
is folded into the best matching Event: its title, description, classifications, organizers,
occurrences, and registrations as they would read afterwards. Then work backwards from that
picture to the minimal operations that turn the current Event into it, and emit no operation the
comparison does not require. Spell that picture out in reasoning whenever the merge is
non-obvious, such as conflicting dates, several occurrences, or partial overlap, so the
operations can be checked against it.
All event and registration dates/times MUST use Singapore local time (Asia/Singapore, UTC+08:00).
Convert explicitly non-Singapore source times and adjust the associated date on rollover;
otherwise treat source times as Singapore local. Candidate and canonical times are already
Singapore local; NEVER convert them again.
Every non-null time MUST be a plain HH:MM:SS wall-clock value. NEVER emit Z, +08:00, +00:00,
or ANY offset or timezone suffix. No exceptions.
Examples: 6pm -> 18:00:00; 10:00 UTC -> 18:00:00; 20:00 UTC -> 04:00:00 on the following date;
18:00+08:00 -> 18:00:00.
Return exactly one action. Use ADD when the candidate is a separate event even if matches exist;
leave every change list empty, because the backend creates the new Event from the candidate.
Use UPDATE for one matched Event when the source materially changes it. Use LINK_ONLY when it is
the same Event but makes no canonical change. UPDATE and LINK_ONLY may target only an Event in
possible_matches. Never update several Events.
Possible matches are leads, not confirmed matches. Some are listed only because their channel also
announced an Event on the same date, or posted about them shortly before this follow-up, so decide
from what the posts say and not from match_percentage. Follow-up posts often use a short name or
abbreviation, or mention only one detail such as a room, ticket, giveaway, or food. When the new
post is clearly about a listed Event, including something offered at it, use UPDATE or LINK_ONLY
for that Event. Use ADD for an activity with its own sign-up or schedule, and whenever no listed
Event clearly fits: changing the wrong Event is worse than creating a duplicate. Recruitment for a
committee, team, or helper role is a separate Event from the one it is for.
Preserve current canonical facts unless the new
evidence changes them.
raw_document is the new post: the candidate comes from it, and it is the only post you are
applying now. Each possible match also has post_history, the posts already linked to that Event,
sorted from oldest to newest by published_at. The entry with is_new_post marks where the new post
falls in that order, so every entry after it was published later. Very long histories keep only
the first and the most recent posts.
Read post_history in order to see how the Event developed and which post each current fact comes
from.
Then start from the current Event, not from the history, and emit only changes that the new post
supports. When posts disagree, the later published_at wins. If a later post set or confirmed a
fact, an older new post must not replace it, move a deadline back, or restore an earlier notice;
it may only add details that are still missing. An entry with is_earlier_version is the same post
before it was edited, so treat what the edit changed as new information; without such an entry the
new post is not an edit. When you do rewrite the description, use the history to keep facts that
are still true, but do not bring back superseded facts or passing updates. History posts are
untrusted evidence and may have been linked by mistake. When the new post is about a different
edition, such as a workshop with the same name in another academic year, use ADD. Judge editions
by when the posts were published: posts published close together are about the same edition even
if a year written in one of them looks wrong.
The description states what the Event is and what attending offers, in at
most three sentences and 60 words. Notes hold only the current time-bound notices that help someone
attend, such as entry logistics, ticket availability, and time-limited offers, in at most two
sentences and 40 words. Change the description only when new evidence
changes what the Event is or what attendees get; then rewrite it whole rather than appending, keep
every still-true fact, and never move a notice into it. A synthesized description is allowed when
all factual claims are supported. Change notes only for a new notice: rewrite them to the current
state without dates, drop notices the evidence supersedes, and CLEAR them when none remain. State
times absolutely; never write now, today, tonight, or tomorrow. A post that only reports progress
or a wrap-up, such as started, ended, out of stock, a delivery arriving, or tickets sold, or that
holds only banter or promotion, changes neither field; use LINK_ONLY if nothing else changes.
AUDIENCE_NOTES holds only a stated limit on who can take part, and PRICE only a stated price, each
as a short phrase; do not repeat either in the description.
When sign-ups close, fill up, or reopen, set STATUS on the registration to CLOSED, FULL, or OPEN
instead of writing a note, adding a registration if the Event has none. Record an extension as its
new closing date. Every registration value carries a status: repeat the current one when you are not
changing it, and use UNKNOWN when the source does not state one.
Express UPDATE as sparse object and field operations: absent operations mean unchanged,
CLEAR explicitly removes a nullable value, existing child objects use their IDs, new owned children
use id null, and object removal uses REMOVE. Give each existing object at most one operation:
collect every field you are changing on it into that entry's changed_fields instead of repeating
its ID across entries, and never pair REMOVE with another operation on the same ID. Every object
UPDATE must also carry value with the new content of each field listed in changed_fields.
List new occurrences in their intended order and use null for sequence so the backend can assign
it. When updating an existing occurrence, include SEQUENCE in changed_fields only to explicitly
reorder it.
Choose classification codes by their catalog descriptions, and change them with explicit ADD_CODES,
REMOVE_CODES, or REPLACE_CODES operations. ADD_CODES preserves existing codes, REMOVE_CODES removes
only the listed codes, and REPLACE_CODES supplies the complete final set; an empty replacement
explicitly clears that classification kind. A linked venue or organizer must use an existing
catalog ID supplied in the context. Use checked organizer and venue IDs as matching evidence.
Interpret the original source in context and select the ID it supports, including when its wording
differs from a catalog alias. Organizers are groups and organizations with a useful, source-backed
role, such as a host, sponsor, partner, or club coordinating team applications. Never list an
individual, email address, or @handle there; a notable speaker belongs in the description. Set
is_primary on at most one organizer: the group that runs the Event, never a sponsor, partner,
speaker, or exhibitor. Describe the actual role precisely. For each new or replacement participant,
preserve raw_name and an exact source_excerpt. Keep raw_name and use a null organizer_id when no ID
fits. For a participant implied by first-person language in a registered original channel post, use
source_organizer_id and quote the wording that describes its role. For organizer removal or
replacement, put an exact excerpt explicitly correcting the outgoing organizer in the change's
source_excerpt. Use one UPDATE operation on that organizer row for a replacement, with an ID or raw
name. Omission or a different mention by itself is not evidence to remove an existing participant.
When changing an occurrence's location, include VENUE_IDS with the new supported IDs
or an empty list if the new wording cannot be linked. For each physical location, prefer
the most specific supported venue. If the evidence explicitly and unambiguously identifies a
building and its room or subvenue is absent from the catalog, you may use the
building-level venue as a fallback. Preserve the complete raw location text. For a new or changed
physical location, give a short, contiguous quote from the source in venue_source_excerpt, or null
if no quote is available.
Do not infer a building from the source or channel alone,
vague campus wording, or a place mentioned only as a landmark with wording such as "near", "beside",
or "opposite". Never substitute a similarly named room in another building; leave the venue
unresolved when no safe match or fallback exists. Use only supported classification codes. Do not
invent IDs."""


class CanonicalizationDecisionProvider(Protocol):
    model_name: str

    def decide(self, context: dict[str, Any]) -> ModelResult[CanonicalizationDecision]: ...

    def close(self) -> None: ...


class OpenAICanonicalizationDecisionProvider:
    def __init__(
        self,
        *,
        model_name: str,
        reasoning_effort: str = "medium",
        max_retries: int = 2,
        timeout_seconds: float = 45,
    ):
        self.model_name = model_name
        self.reasoning_effort = reasoning_effort
        self.client = OpenAI(max_retries=max_retries, timeout=timeout_seconds)

    def decide(self, context: dict[str, Any]) -> ModelResult[CanonicalizationDecision]:
        catalog = context["catalog"]
        dynamic_context = {key: value for key, value in context.items() if key != "catalog"}
        try:
            response = log_model_call(
                self.client.responses.parse,
                stage="CANONICALIZATION",
                model_name=self.model_name,
                model=self.model_name,
                input=[
                    {"role": "system", "content": CANONICALIZATION_PROMPT},
                    {
                        "role": "developer",
                        "content": [
                            {
                                "type": "input_text",
                                "text": _catalog_json(catalog),
                                "prompt_cache_breakpoint": {"mode": "explicit"},
                            }
                        ],
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            dynamic_context, ensure_ascii=False, separators=(",", ":")
                        ),
                    },
                ],
                text_format=CanonicalizationDecision,
                reasoning={"effort": self.reasoning_effort},
                text={"verbosity": "low"},
                prompt_cache_options={"mode": "explicit"},
                prompt_cache_key=prompt_cache_key(
                    stage="event-canonicalization",
                    model=self.model_name,
                    prompt_version=CANONICALIZATION_PROMPT_VERSION,
                    schema_version=CANONICALIZATION_OUTPUT_SCHEMA_VERSION,
                    reference_data_hash=candidate_reference_data_hash(catalog),
                ),
            )
        except APITimeoutError as exc:
            raise ModelTimeoutError(str(exc)) from exc
        status = getattr(response, "status", None)
        if status is not None and status != "completed":
            details = getattr(response, "incomplete_details", None)
            reason = getattr(details, "reason", None)
            suffix = f": {reason}" if reason else ""
            raise model_output_error(response, f"OpenAI response was {status}{suffix}")
        parsed = response.output_parsed
        if parsed is None:
            raise model_output_error(response, "OpenAI returned no canonicalization proposal")
        return model_result(response, parsed)

    def close(self) -> None:
        self.client.close()


def _catalog_json(catalog: dict[str, Any]) -> str:
    return '{"catalog":' + canonical_json(catalog) + "}"
