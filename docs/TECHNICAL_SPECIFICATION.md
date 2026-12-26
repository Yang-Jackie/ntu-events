# NTU Events technical specification

Current behavior and technical guardrails. See the
[business requirements](BUSINESS_REQUIREMENTS.md) for product scope,
[architecture](ARCHITECTURE.md) for ownership, and
[implementation plan](IMPLEMENTATION_PLAN.md) for progress.

## 1. Purpose and level of detail

Read technical statements according to their purpose:

- **Guardrail:** an approved product, safety, security, or data-integrity constraint.
- **Current behavior:** a description of the implementation that may evolve.
- **Candidate direction:** an approach to evaluate in its owning milestone.

Current-behavior sections describe implemented mechanisms, not permanent design
requirements. Use code, schemas, and tests for exact contracts; summarize important
verified changes here.

## 2. Technical goals

The system should:

- Collect event information from heterogeneous approved public sources
- Preserve provenance and enough source evidence for audit and reprocessing
- Convert source observations into reviewable event candidates
- Maintain normalized event, occurrence, organizer, classification, and
  location data
- Prevent unsafe duplicate creation and stale writes to canonical events
- Support building-level geographic discovery
- Expose a stable contract to the web application
- Make ingestion and processing failures inspectable
- Remain maintainable by a solo developer or small team

Correctness, traceability, and ease of change are more important than
internet-scale throughput.

## 3. Implemented baseline

The repository currently uses:

- Python 3.13 and Django 5.2
- Django REST Framework and `drf-spectacular`
- PostgreSQL 18 with PostGIS 3.6 through Docker Compose
- Next.js 16 with TypeScript
- A generated TypeScript API contract in `packages/api-client`
- Django Admin for internal operations
- A database-backed ingestion worker
- `uv` and `pnpm` with committed lockfiles
- Ruff, pytest, Prettier, ESLint, TypeScript checks, Vitest, Django checks, and
  API-contract drift checks

These are current implementation facts, not requirements for later
capabilities. Material changes should be justified against an observed need and
reflected in the relevant documentation.

## 4. Engineering principles

### Modular application

Keep the backend as a modular Django application unless a demonstrated
operational need justifies another service boundary. Background processes may
run separately while using the same application workflows and domain data.

### Canonical data ownership

The normalized database is authoritative for what the product displays.
Retrieval tools and models produce observations or candidates; they do not
directly determine canonical or visible event state.

### Evidence and provenance

Retain enough immutable source evidence and processing metadata to explain an
event, diagnose failures, and support later reprocessing. Retention may differ
by source and outcome when privacy, volume, or platform constraints require it;
decide that policy with each source integration.

### Development data lifecycle

Through Milestone 9, local database rows and application raw storage are
disposable development state. A change may require a clean rebuild rather than
a data migration or backfill for rows produced by an older implementation.
Schema migrations must still build and validate a fresh database, and all
behavioral guarantees must hold for data created and processed by the current
version.

State required to enter the retained personal-use trial must be reproducible
from version-controlled migrations, catalogs or fixtures, documented
configuration, and repeatable source registration or ingestion. Manually
curated database-only state cannot be the sole copy of required catalog or
configuration data. Milestone 10 is the durability boundary: after its clean
starting state is established, later changes must account for existing retained
data through compatible changes, migrations, or explicit reviewed backfills.

### Source-appropriate processing

Prefer reliable structured source data when it exists. Use model-assisted
interpretation for genuinely unstructured material. Keep permissions, schema
validation, persistence, and user-visible decisions in deterministic
application code.

### Incremental complexity

Do not add infrastructure or abstractions before the active vertical slice
demonstrates the need. In particular, the initial product does not require
microservices, Kubernetes, streaming infrastructure, a vector database, or a
dedicated search engine.

## 5. System boundaries

[Architecture](ARCHITECTURE.md) describes current repository ownership and the
preferred dependency direction. In summary, Django owns domain data, workflows, internal
review, and the API; Next.js owns presentation; the generated client carries
the API contract; and PostgreSQL/PostGIS owns normalized relational and
geographic state. Raw content remains behind an application interface rather
than becoming canonical product data.

## 6. High-level data flow

```text
Approved source
    ↓
Retrieval and preserved source observation
    ↓
Candidate interpretation
    ↓
Validation and review
    ↓
Venue and canonical-event processing
    ↓
Owner-visible event data
    ↓
Versioned API and map/list interface
```

Stages should leave enough state to inspect success, failure, and reruns. The
exact stage boundaries and state transitions should evolve with the workflow
being implemented rather than being fixed by this overview.

## 7. Core concepts

Preserve these distinctions:

- A source representation identifies one logical published item; raw source
  documents preserve individual retrieval observations of it.
- An EventCandidate is a provisional interpretation, while Event and occurrence
  records are canonical product data.
- One Event may have several attendable occurrences with different schedules,
  locations, attendance modes, meeting access, or registration details.
- Raw location wording remains separate from normalized buildings and venues.
- Provenance and workflow records explain how source evidence affected the
  canonical Event graph.

Exact fields, cardinality, constraints, and state transitions follow the
implemented workflow rather than this summary.

## 8. Current ingestion behavior and source direction

### Current first ingestion source

The first implemented ingestion source, and the first intended for the retained
personal-use trial, is selected public Telegram broadcast channels accessed
through the owner's authenticated Telethon session. The current pipeline:

- Registers channels as independent sources
- Retrieves text, captions, and URL metadata attached to message entities and
  public buttons
- Uses model-assisted screening and candidate extraction
- Persists durable job, invocation, screening, extraction, candidate, and
  source-evidence records; the separate canonicalization worker persists plans
  and canonical provenance
- Retains relevant, uncertain, and failed content while keeping reduced audit
  metadata for confirmed non-events
- Exposes operations through commands, Django Admin, and a polling worker

The [development guide](DEVELOPMENT.md) documents setup and commands.

Model names and reasoning effort are independently configurable per stage via
`OPENAI_<STAGE>_MODEL` and `OPENAI_<STAGE>_REASONING_EFFORT`, where `<STAGE>` is
`SCREENING`, `EXTRACTION`, or `CANONICALIZATION`. All three stages default to
`gpt-6-luna`. Screening uses `low` reasoning effort by default. Extraction and
canonicalization use `medium`. Docker Compose passes these environment
settings to the backend and both workers. Recreate those containers after
changing their environment settings. These settings do not automatically
repair existing candidates or canonical Events; changing effort alone does not
invalidate successful screening or extraction reuse.

All three model stages use a 45-second SDK timeout and two SDK retries. This is
per HTTP attempt, not a total request deadline; three timed-out attempts can
take about 135 seconds plus SDK retry delays. Screening and extraction record
an exhausted timeout as a failed batch, continue other batches, and retain
failed message IDs for a later ingestion rather than retrying the timeout at
application level. Model adapters translate exhausted SDK timeouts to the shared
`ModelTimeoutError`, which is recorded as the invocation error type; the original
SDK exception remains chained as its cause. Canonicalization records a review
plan on timeout and continues with the next candidate.

Workers emit UTC-timestamped JSON workflow logs with job, candidate, batch and
attempt identifiers, phase starts and durations, sanitized SDK retry notices,
plan outcomes, and available provider request/response IDs and token/cache
counters. Extraction logs separate executor queue wait from model-call elapsed
time. Logs exclude source text, prompts, raw model output, exception messages,
headers and credentials; missing usage is reported as unknown, not zero.

A stale RUNNING ingestion job is requeued with the same identity and a new
attempt number. For Telegram screening, a later attempt replaces the job's
per-message screening result, while each model invocation remains retained as
attempt history. This lets a reclaimed attempt continue without a uniqueness
failure after an earlier attempt persisted a failed screening result.

### Other sources

The NTU CCDS events site was used as structured-source research and remains a
candidate for later official-site ingestion. It is not the implemented first
ingestion pipeline.

Each future source should choose the least complex reliable retrieval and
interpretation method. Shared workflow rules should remain source-neutral,
while access and parsing behavior may be source-specific.

### Retrieval safety

Browser or managed retrieval, when introduced, must remain bounded to approved
public content. Authentication beyond approved owner access, submissions,
purchases, CAPTCHA bypass, and other external state changes require separate
authorization and are outside ordinary ingestion.

Treat source content and provider output as untrusted.

## 9. Current processing behavior

This section summarizes the implemented workflow and the trust properties it
currently provides. Exact thresholds, status transitions, and payload mechanics
remain implementation details that may be revised with tests and observed
evidence while preserving the stated trust properties.

### Candidate contract

The candidate contract retains complete model output even when the source facts
are incomplete, ambiguous, or internally inconsistent. Missing source facts
use explicit unknown or empty representations. Occurrences have candidate-local
references so registrations can identify their intended occurrence.

Extraction receives a snapshot of supported classifications, venues, and organizers.
Classifications are categories, topics, and perks. The descriptions stored with
the codes tell both models when to use them, so change a definition there and
not in a prompt. The model may suggest those values, while
unmatched venue and organizer wording and unsupported codes remain available for
review. Model suggestions do not create or modify trusted
canonical records. When source wording or a recognized location code
unambiguously identifies a building but the precise room or subvenue is absent
from the catalog, extraction and canonicalization may use the corresponding
building-level venue while preserving the precise raw wording. They must not
infer that fallback from source identity, vague campus wording, or a place used
only as a nearby landmark; those cases remain unresolved and reviewable.

Extraction and canonicalization place their stable reference catalog behind an
explicit provider cache boundary and send source- or candidate-specific evidence
after that boundary. This lets repeated calls reuse the catalog without writing
each dynamic suffix into the prompt cache. A short checklist follows the source
content in both calls, because the catalog separates that content from the
instructions.

Extraction sends the first batch of a job alone and the rest in parallel. The
first call stores the reference catalog in the provider's prompt cache, so the
others do not pay the full price for it. If the first batch fails, the rest still run.

Rules that several prompts need have one definition in code: `SERIES_RULE`,
`TIME_RULE`, `CLOSING_DATE_RULE`, `DESCRIPTION_RULE`, and `NOTES_RULE` in the
contracts, `VENUE_RULE` and `ORGANIZER_RULE` beside the reference catalog, and
`OPPORTUNITY_RULE` for screening and extraction. Change a rule there, not in one
prompt.

Extraction also receives up to five channel posts published before each post in
the batch, as `context_posts`. A short post such as "last hour!" often makes
sense only with them, and in daily use a new post can be the only one in its
batch. The model may take an event's name from a context post, but no other fact,
and it creates no candidates from them. Posts that screening rejected are not
stored, so they are not included.

Candidate schemas and extraction instructions are versioned so changed
semantics can be reprocessed safely.

The candidate keeps a stable description of what the event is and what
attending offers separate from notes. Notes hold current time-bound notices that
help someone attend: entry logistics, ticket availability, and time-limited
offers. They state times absolutely instead of relative words
such as "tomorrow". A follow-up that only reports progress or a wrap-up fills
neither field. Notes count as useful information beyond a title.

Short separate fields hold who can take part (`audience_notes`) and what it costs
(`price`). Both stay empty unless the source states them. A registration has its
own status, set to CLOSED, FULL, or OPEN only when the source says so. A sign-up
or application period belongs to a registration, not to an occurrence, so
recruitment usually has no occurrence. The end of an early-bird or other limited
offer is a note, not the registration's closing date.

The screening and extraction prompts apply the
[product definition of an event](BUSINESS_REQUIREMENTS.md#3-what-counts-as-an-event).
Screening keeps a post that only changes an announced event, such as closed
sign-ups or a new room. A recruitment post also yields the event it recruits for
only when it gives that event's date or a way to sign up to attend it.

Extraction and reconciliation use the same product rule for
[a series and its sessions](BUSINESS_REQUIREMENTS.md#3-what-counts-as-an-event).
Extraction creates one candidate for each session that is its own event.
Reconciliation matches such a session only to its own Event, not to the series or
another session. One post updates one Event per candidate, so a post about a
whole series that was split updates at most one of its Events.

Extraction labels a post that assumes readers already know the event as a
follow-up. The label matters: matching compares follow-ups with the channel's
recent Events.

Telegram link targets and their visible labels remain part of the raw source
observation even when Telegram stores them outside the message text. They are
untrusted evidence supplied to extraction, not URLs the ingestion workflow
follows. Candidate registration URLs represent external sign-up actions.
Occurrence meeting URLs represent direct public access to an online or hybrid
attendance option; general pages, forms, stores, and informational links are
not meeting access.

### Validation

Structurally malformed, truncated, or unassociateable provider output creates
no candidate. The source observation, failed invocation, error metadata, and
available provider response remain inspectable for diagnosis.

Once an event candidate is structurally interpretable, validation records
structured issues without discarding it. A candidate is BLOCKED only when its
title is missing, it contains only a title and categories and no other useful event information,
occurrence references are duplicated, an occurrence-scoped registration has a
missing or unknown reference, an occurrence ends before it starts, or a
registration closes before it opens. Other incomplete or inconsistent optional
facts remain review issues. A useful sparse candidate may still proceed without
an occurrence, date, venue, organizer, registration, or resolved classification.
Product-scope eligibility is not used to reject an extracted candidate.

A useful registration may be projected even when its source-provided display
name is missing. The canonical record receives a neutral label while the
missing name remains a candidate issue. Invalid URLs and inconsistent optional
fields remain visible in the effective payload; independently useful registration
details are preserved when they can be attached to an event or occurrence
without guessing ownership. An event-scoped registration that also names an
occurrence stays on the whole Event, and the occurrence is ignored.

The candidate keeps each link as the source wrote it. Registration and meeting
links that omit the scheme, such as `example.com/signup`, are stored on the Event
with `https://` so that a browser can open them.

For an automatic no-match ADD, the candidate remains the complete evidence
record while projection omits data that cannot safely form canonical storage.
Occurrences without a start date are not projected; inconsistent optional time
precision and invalid optional URLs are cleared rather than guessed; and an
occurrence-scoped registration is omitted when its occurrence cannot be
projected. These omissions never mutate the candidate payload.

### Venue resolution

The current worker preserves raw location text alongside any canonical venue
link. The reviewed registry supplies the venue records.

Extraction and reconciliation use the source context and venue registry to
select IDs. The prompts ask for the most specific known room and allow a
building fallback when the source identifies the building and the room is
absent from the registry. A nearby landmark alone cannot establish a venue.

Duplicate matching still checks model suggestions against reviewed names, room
codes, and aliases. That lookup uses bounded spelling normalization and explicit
building context to disambiguate a room label.
[Plans use the model's interpretation](#model-led-attribution).

Location changes in UPDATE plans are checked. When an update changes the
location wording, the model's `venue_ids` become the occurrence's venues, even
if the model does not list that field as changed. An empty answer removes the
existing link and raises a flag. Unrelated updates preserve existing locations.
Owner repairs to unapplied plans use explicit venue selections. The read-only
`review_locations` command groups location wording, registry matches, and
current assignments for review. Catalog changes take effect during future
planning. Existing Events can be edited in Admin.

### Organizer resolution

Extraction receives the organizer registry with reviewed names and aliases.
Organizers are groups and organizations: the host, and other participants whose
roles help readers understand the event. The model records the name as written,
the stated role, a source excerpt, and an optional ID. For example, a club
coordinating team applications can be recorded with that role. The prompts ask
the model to name notable speakers in the description instead of listing
individuals. The backend also drops an organizer name that is an email address
or @handle. The prompts reserve `is_primary` for the one group that runs the
event, and leave it unset when no group clearly does. First-person wording in an original
Telegram post can identify a participant when the owner has associated the
source with that organizer. Forwarded invitations do not support that inference.
For a forwarded post, the pipeline stores and sends the model the original
channel's name, post link, and publication time when Telegram provides them. A
forward from a person is marked as forwarded without naming them.

Duplicate matching still checks the selected IDs against the registry names and
aliases and the source excerpt.

The Event API returns the registry name for a linked organizer and the raw
name for an unlinked organizer. It includes the stated role where available.
Unlinked entries have a null ID and contribute no organizer signal to matching.

### Model-led attribution

ADD plans create drafts. Automatic UPDATE uses the same policy for every matched
Event, whatever its publication status.

- Extraction uses the source and registry to select venue and organizer IDs
  and preserve the source wording. Every ADD uses those selections. For an
  UPDATE, reconciliation uses the candidate, original source, and current Event
  to select or revise the IDs. An eligible ID can be applied when
  the context supports it, even if the wording differs from a registry alias.
- The model decides whether the source explicitly corrects an organizer
  attribution. It can remove the outgoing organizer without a replacement,
  or replace it with a linked organizer or a source-backed raw name. An omitted
  name or a new participant alone does not imply removal.
- The backend checks that IDs refer to existing registry records and that a
  linked venue meets the existing eligibility rules. It drops invalid links,
  retains available raw wording, and flags missing or invalid links for review.
  For a venue, the model can supply `venue_source_excerpt` on the occurrence.
  When that field is empty, the raw location supplied in the proposal serves
  as the quote. The field is optional in saved candidates and plans.
- Missing quotes and quotes that cannot be found in the source raise grounding
  flags. The backend checks for a contiguous excerpt after normalizing case and
  whitespace. An otherwise valid plan can apply with flags. An organizer
  row requires an existing ID or a raw name, so an invalid identity change
  without either leaves the existing row in place for review.
- Each eligible selected venue gets a review flag if its name, code, room code,
  and verified aliases are all absent from the original source text. This
  uses location spelling normalization and checks each venue independently.
  An otherwise valid plan keeps the model-selected ID and raw location wording.
- Plan shape, target and child ownership, and stale-write checks still govern
  application. Registry maintenance, manual corrections, publication, and
  verification remain owner-controlled. The generated proposal and source
  evidence stay available for review in Django Admin.

Duplicate matching retains its existing wording checks. An update to a published
Event can appear in discovery immediately, including a wrong link, so review its
flags in Django Admin. See [publication behavior](#publication).

### Canonicalization and duplicates

`EventCandidate` owns both the immutable extracted payload and an effective
payload initially copied from it. Its lifecycle is BLOCKED, READY, or PROCESSED.
BLOCKED includes invalid candidates and manual rejection reasons; there is no
separate candidate-level REJECTED state. A reviewer may edit only a BLOCKED
candidate's effective payload and notes. A valid repair moves it to READY and
thereby approves it for the same canonicalization queue as a newly extracted
READY candidate. Creating the candidate's sole `CanonicalizationPlan`,
regardless of that plan's status, moves the candidate to PROCESSED and freezes
candidate editing. Later corrections belong to the plan before application or
directly to the canonical Event after application.

Ingestion and canonicalization run as separate background processes. A
source-specific ingestion job succeeds once retrieval, screening, extraction,
and candidate persistence finish; canonicalization outcomes do not change that
job status. A source-neutral worker serially selects every READY candidate that
has no plan, reconstructs its raw evidence through the candidate's extraction
provenance, and runs matching and canonicalization. It takes candidates in
source publication order, not extraction order, because extraction batches
finish out of order. Candidates from a queued or running ingestion job wait
until that job finishes, so a stopped ingestion worker can hold them back.
PostgreSQL session advisory
locking permits at most one canonicalization worker globally. An API timeout
after SDK retries creates a review-required plan with the failed invocation and
error recorded, moves the candidate to PROCESSED, and lets the queue continue.
There is no application-level timeout retry or backoff. Other unexpected worker
errors, such as a lost connection, leave the candidate READY and terminate the
process visibly. Docker Compose then restarts the worker, which tries the same
candidate again. These restarts have no limit, so an error that repeats after the
model has answered also repeats the model call. Model-output
and structured-output validation failures are retried up to three total model
attempts per candidate, with each attempt persisted separately. This includes an
answer whose object changes are incomplete, such as an UPDATE that names changed
fields without their new values. An attempt that fails the output schema keeps
its error but not the raw answer. Exhausting that
bound creates a review-required plan and lets the serial queue continue.

Each extracted candidate also records whether it is an event announcement,
event follow-up, or unknown. Matching uses the follow-up label to widen the
shortlist, as described below. The label does not alter application behavior.

A READY candidate first retrieves a bounded canonical-Event pool instead of
scanning every Event graph. PostgreSQL `pg_trgm` and a GiST index return the 10
nearest normalized titles; exact source-representation and registration-URL
matches plus bounded occurrence-date, canonical-organizer, and canonical-venue
lookups are unioned into that pool. Organizer and venue matching use only
model-selected IDs backed by the registry checks. Matching deliberately
compares only the current canonical Event graph, not payloads from its prior
observations.

The pool receives a fixed additive matching score with no available-field
denominator and no identity gate. Weights are title 65%, normalized registration
URL 15%, occurrence date 10%, organizer 4%, venue 4%, and registered source 2%.
Missing and nonmatching facts contribute zero. Title uses trigram similarity, a
normalized exact registration URL gets full credit, an exact date gets full
credit, and a date within one day gets 40% date credit. When the nearest known
candidate/Event dates are at least 120 days apart, date similarity is -2 and
therefore subtracts 20 score points. Organizer and venue sets use overlap
similarity.

A possible match normally scores at least 30%. Two kinds of Event are shortlisted
below that score, because posts often name an Event differently from its title:
an Event from the same source with the same occurrence date, and, for a
follow-up post, the three Events that source posted about most recently in the
preceding 14 days. The model decides whether any of them is the same Event. Only
the five highest scores are stored as `CandidateMatch` evidence. Each record explains field availability,
weight, similarity, signed contribution, retrieval reason, and evidence
signals. The score is matching evidence, not a probability. The plan snapshot
presents it as a percentage and copies the complete candidate Event snapshots
used by reconciliation.

The owner-operated slice accepts the current weights and threshold with the
existing focused coverage. Additional fixture calibration is evidence-driven,
not a prerequisite for the Event API; revisit it when observed duplicates or
false matches show that adjustment is needed.

No qualifying match creates an ADD plan automatically, including for sparse
follow-ups. When matches exist, the reconciliation model receives the
candidate payload, raw source document, titles of the other candidates from the
same post, current catalog, and complete snapshots of up to five possible Events.
It decides about that one candidate, because each of the others gets its own
decision. It must choose exactly one ADD, UPDATE, or
LINK_ONLY action against at most one Event. Multiple matches are alternatives,
never several mutation targets. For ADD the model returns only the choice and its
reasoning: the backend builds every new Event from the candidate, with or without
matches.

Each possible Event also carries its post history: every post already linked to
it, from oldest to newest by publication time, with its text and links. The
history marks where the new post falls and which entry, if any, is its earlier
version. It keeps the first post and the most recent ones when more than 20 are
linked. The history is evidence for judging which facts
are current: the model starts from the current Event, applies only what the new
post supports, and lets the later publication win a conflict. An older post may
add missing details but not replace newer facts. Matching does not use the
history.

An ADD copies the candidate's description, notes, audience, price, and
registration status. Reconciliation
changes the description only when new evidence changes what the Event is or what
attendees get, and then rewrites it whole instead of appending. It rewrites
notes to the current state when a new notice arrives, without dates, and clears
them when no notice remains relevant. A post that only reports progress or a
wrap-up changes neither field and yields LINK_ONLY when nothing else changes.
Sign-ups that close, fill up, or reopen change the registration's status instead
of the notes.

`CanonicalizationPlan` preserves the immutable generated proposal separately
from its editable effective proposal. ADD carries a complete new Event graph.
UPDATE uses sparse operations: existing owned objects reference their IDs, new
owned objects use a null ID, whole-object deletion is REMOVE, unchanged fields
have no operation, and scalar clearing is explicit CLEAR. Classification updates
use explicit ADD_CODES, REMOVE_CODES, or REPLACE_CODES operations; an empty
replacement explicitly clears that classification kind. LINK_ONLY contains no
canonical mutations. Event-to-Event merging is outside this workflow.

Before validation, the backend prepares the effective proposal of a generated
plan. It first omits each newly added occurrence that has no start date, such
as a series session the source names without dating. Each omission records an
`UNDATED_OCCURRENCE_OMITTED` domain flag whose path refers to the unchanged
generated proposal. A registration scoped to an omitted occurrence moves to the
Event, so its sign-up link is not lost. The rest of the plan proceeds; an UPDATE
left without changes becomes LINK_ONLY. Changes to existing occurrences and owner
repairs to a plan still require valid dates.

For a new Event, the backend next leaves out values that canonical storage
cannot hold, so one of them does not reject the Event. An all-day or date-only occurrence loses its times, and an end
time without a start time or end date is dropped. Invalid links and registration
times without a date are cleared, and a registration left empty is removed. Only
active classification codes are kept. Each kind with omitted codes, such as a
category code placed under topics, records an
`UNSUPPORTED_CLASSIFICATION_OMITTED` domain flag listing them. The generated
proposal keeps the original values.

Occurrences added by an UPDATE follow the same occurrence rules. When an UPDATE
gives times to an existing occurrence that is all-day and stays all-day, the
backend ignores those times and applies the rest. Other invalid changes to
existing occurrences still reject the plan. Unsupported classification codes in
an UPDATE are left out and flagged in the same way as for a new Event. A change
that names only unsupported codes is dropped, so an unsupported replacement never
clears the existing codes.

The backend then fills in omitted sequence numbers on newly added occurrences.
For a new Event it assigns free numbers starting at 1 in proposal order. When
adding occurrences to an existing Event it starts after the highest reserved
number and uses earlier free slots if it reaches the storage limit. Explicit
sequence changes still pass the same range and uniqueness checks.

Proposal shape, target membership, child ownership, required fields, catalog
references, and supported classification codes are hard application checks. A
failure rejects the whole plan and writes none of it. Unsupported codes reach
this check only in an owner repair, because the preparation above removes them
from generated plans. Domain-plausibility and
grounding concerns can be recorded without rejecting a plan. Current automatic
grounding flags cover synthesized descriptions and venue and organizer checks.
A model may synthesize a concise combined description with supported facts.
The original announcement carries the full context for readers.

Object-operation shape and child ownership are checked before projecting the
resulting Event graph. Missing ADD/UPDATE values and malformed direct planning
inputs produce retained REJECTED plans rather than escaping as worker errors.
Expected Pydantic failures when constructing resulting occurrence or registration
state are recorded as hard issues; unrelated programming and infrastructure
errors retain their visible failure behavior. Organizer positions and occurrence
sequences are checked against the database's positive-small-integer range before
application. Sequence reordering stages existing occurrences at unused values
within that range, avoiding fixed-offset overflow and collisions.

Canonicalization supports the Event model's COMPLETED occurrence status so
unrelated changes can preserve a completed occurrence. Extraction retains its
separate announcement-status vocabulary; this does not allow it to infer
completion from an announcement.

Application is transactional, version checked, and idempotent. UPDATE and
LINK_ONLY plans carry a hash of the complete target graph and become STALE if
the Event changes before application. Successful actions create or reuse an
`EventSourceLink`, append an immutable `EventObservation`, and ADD/UPDATE actions
record `EventRevision` before/after snapshots. Applied plans and PROCESSED
candidates are immutable through this workflow.

Reconciliation receives a snapshot of the latest committed Event graph. Manual
edits made before that snapshot are therefore visible to the decision provider,
but source-derived canonical fields are not manual overrides: a valid later
automatic UPDATE may replace them. The graph hash prevents a plan from applying
if the Event changes after its snapshot. The current owner-operated scope does
not add an application-owned manual-edit audit trail or field-level protection.
Publication and verification state remain owner-controlled and are not writable
through canonicalization proposals.

### Publication

New canonical Events default to DRAFT. The owner controls publication and
verification state in Django Admin. An UPDATE preserves the Event's publication
status. If the Event is already PUBLISHED, applied changes can appear in local
discovery without another publication action.
Automatic publication requires evidence-based thresholds and an explicit later
decision. Local PUBLISHED status is discovery visibility, not approval for
public deployment.

## 10. Current API and web behavior

The backend exposes versioned API endpoints documented through OpenAPI. The
committed schema generates the TypeScript contract used by the web
application. Generated files are changed through the repository generation
workflow rather than edited manually.

The read-only discovery contract exposes `GET /api/v1/events/` and
`GET /api/v1/events/{id}/`. Numeric IDs are stable API identifiers; slugs are
presentation data. Both endpoints expose only PUBLISHED Events, so draft,
pending-review, withheld, and archived records remain internal and detail
lookups for them return not found. Verification state is returned as
information and does not independently grant visibility.

The list response contains compact Event metadata, audience, price, categories,
topics, perks, organizers, registrations, and matching occurrences with schedule,
attendance, raw location, venue, building, and resolved map-point data. Detail
adds descriptive fields, including the description and current notes, meeting
links, and public source links. It never exposes raw documents,
candidate payloads, model output, or internal workflow records. A venue's own
point is returned when present; otherwise its building point is used.

The list accepts `q`, `date_from`, `date_to`, `attendance_mode`, `category`,
`topic`, `perk`, `registration_open`, `building`, `bbox`, `ordering`, and `page`.
`q` matches titles, descriptions, notes, audience notes, and organizer names,
including registry aliases and unlinked names.
Date bounds use occurrence overlap semantics. Occurrence-level filters restrict
the nested occurrences returned by the list, while detail always returns the
complete Event. `bbox` uses WGS84 `west,south,east,north` bounds and, like the
building filter, excludes online-only or unresolved locations. Without a
physical-location filter, those occurrences remain visible. Ordering is by the
earliest or latest matching occurrence date with undated Events last, and
page-number pagination returns 50 Events per page.

`registration_open=true` returns Events with a sign-up that is not known to be
closed. The sign-up's status must be UNKNOWN or OPEN, any opening time must have
passed, and any closing time must not have. Without a closing date, it counts as
open while a session it covers has yet to start, or when the Event has no
sessions. This is an inference from the announcements, not a live check.

The list leaves out an Event with no occurrence and no registration deadline once
its latest post is more than 30 days old. The Event is kept, and its detail page
still works. An Event without a dated source post is not hidden this way.

The current discovery API requires no application login because it is limited
to published data and Docker Compose binds both Django and PostgreSQL host ports
to `127.0.0.1`. This is a local network boundary, not identity authentication;
remote access requires a separate approved private-access or authentication
decision.

The web application server-renders published Event list and detail data through
the generated client. Discovery filters, pagination, the selected mobile view,
and map bounds are URL-backed so navigation and detail-page returns preserve the
current context. The default list begins with the current Singapore date and
orders the next occurrence first; past Events remain available explicitly.
Filter choices currently come from the first unfiltered API page, and map
markers from the displayed filtered page. Neither represents all matching data
across pages; the [engineering concerns](TODO.md#discovery-result-coverage-milestone-8)
record this limitation for frontend consolidation.

The interactive map uses MapLibre GL JS in a client-only boundary. OpenFreeMap
Liberty remains the default OSM-derived vector basemap for the local
personal-use phase. A URL-backed on-map development switch can instead render
OpenStreetMap Standard raster tiles for direct visual comparison while
preserving the current bounds and discovery filters. Direct OSM tiles are
limited to normal interactive local use: the application does not prefetch
them, support offline download, or proxy them. Basemap configuration remains
presentation state rather than canonical location data. Occurrences at the
same reviewed map coordinates share one count marker, including different
registry anchors at a documented shared point. The marker lists every distinct
Event and names the represented buildings or places. Distinct coordinates remain
separate, including a venue with its own point inside a building. When only a
building fallback is mapped, list and detail labels retain the more precise raw
location wording, such as a reading room, instead of showing only the building. Settled map movement updates the API `bbox` filter, and mobile
presentation is list-first with an explicit List/Map switch. Hosted basemaps
and their usage terms and operational guarantees must be reassessed before any
approved public deployment.

### Planned UI/UX redesign

The interface described above is the implemented reference prototype. Its
layout and mobile List/Map switch do not prescribe the next design. The
[business requirements](BUSINESS_REQUIREMENTS.md#5-discovery-experience) own the
approved product direction, and the
[UI/UX milestone](IMPLEMENTATION_PLAN.md#5-current-milestone-uiux-and-frontend-consolidation)
owns design exploration, prototype approval, and frontend consolidation.
Calendar and other discovery views are not currently implemented.

### Future map integration (open)

A small reviewed NTU overlay is a possible next experiment. Indoor geometry and
routing remain outside current scope. Institutional NTU/MazeMap integration
requires approved access and evidence of the actual data shape and usage terms.

- A permitted structured export or read API could feed normalized campus layers.
  An iframe or SDK is a hosted integration, not permission to extract its data.
- MazeMap-only records or geometry cannot enter the registry without written
  authorization. Manually noticed venues require independent official NTU evidence.
- Keep basemap configuration separate from canonical locations. Preserve
  project-owned identities and field-level provenance when adding provider data.
- Validate geometry and coordinate order at import, retain required attribution,
  and enforce access controls before serving any non-public indoor information.
- Decide caching, refresh, failure handling, and any OneMap basemap use from the
  authorized source and observed need. Avoid a general provider framework in advance.

## 11. Time and location behavior and direction

The current product interprets event schedules in the NTU Singapore context.
The implementation must preserve date-only and ambiguous source information
without inventing precision. Attendance mode and public meeting access belong
to the occurrence because different sessions of one event may differ.

Extracted candidate times and canonicalization-proposal times are stored as
Singapore local wall-clock values without a UTC offset or timezone suffix.
The generated output schemas for extraction and canonicalization require non-null
times as `HH:MM:SS` with no suffix, using a bounded string pattern, and permit
null. The prompts do not repeat the format. The schemas deliberately omit JSON Schema `format:
time`, whose RFC 3339 timezone-bearing representation conflicts with local
wall-clock generation. Runtime parsing still uses Python time values and the
offset checks below; the narrower generation schema does not rewrite retained
payloads. The model-facing canonicalization schema is versioned separately from
the stored proposal's `canonicalization-plan-v5` marker so generation changes do
not invalidate existing plans.

The prompts instruct conversion of explicitly non-Singapore source
times together with any associated date rollover; source times without a
stated timezone are treated as Singapore local. Canonicalization must not
convert already-normalized candidate or canonical times again. These are model
instructions, not deterministic timezone conversion in application code.

At the model-output boundary, an exact `+08:00` offset is accepted and stripped
because it represents the same Singapore clock value without changing the
associated date. Other offsets are structurally invalid and are rejected
rather than converted without their associated date, because time-only
conversion can silently cross a date boundary. Cross-midnight activities
remain representable through their separate start and end dates. Extraction
represents a stated time range with separate start and end time fields rather
than placing the range in one time value.

The corrected extraction output schema uses a new version, which also changes
the successful-extraction reuse key. Recovery of failed messages should select
those failures explicitly rather than broadly re-extracting successfully
processed overlap messages merely because the generation schema changed.

The current model can retain multiple occurrences and registration windows.
Further edge-case behavior for recurrence, overnight events, and timezone
exceptions belongs to hardening when representative sources require it.

The map initially uses reviewed building-level locations. Precise venue text
can be shown before room-level geometry exists. Coordinates must come from an
approved reviewable source and must not be guessed.

The current non-geographic registry is rebuilt from a version-controlled
reviewed catalog plus a version-controlled snapshot generated from NTU's
public central and NBS facilities directories. Project-owned stable codes
identify location anchors and venues. Location anchors can form a shallow
campus/complex/block hierarchy; every anchor also has a fallback `Venue`, and
attendable rooms or spaces belong to their most specific known anchor. Venue
metadata can include standardized room and level codes, capacity, type, and
the source directories' staff and student-organisation booking flags.

Manual room-code records override generated snapshot rows for the same
physical room, preventing duplicate venues while retaining richer reviewed
metadata. Current and former names are represented through verified aliases
only when globally unambiguous. Buildings, venues, and aliases retain source
URLs and verification times. Catalog synchronization is idempotent, does not
alter existing map points, and rejects geographic fields. MazeMap can inform a
manual coverage review, but MazeMap-only data cannot enter the registry without
written authorization; a venue first noticed there needs independent official
NTU confirmation. Raw or ambiguous wording remains separate and unresolved
rather than creating trusted records.

Building geography is owned by a separate version-controlled WGS84 snapshot.
It covers all active location anchors using reviewed OpenStreetMap objects and
stores a source identifier, source URL, verification time, and positioning
method separately from identity provenance. Most anchors use a mapped point or
the centre of mapped geometry. Numbered teaching wings that OSM does not
distinguish share their parent complex marker, multi-block halls may use an
explicitly labelled derived centre, and temporary relocations remain labelled
as temporary. Rooms and other indoor subvenues receive no invented point and
inherit their building marker through the API. Synchronization is transactional
and repeatable. The retained dataset requires “© OpenStreetMap contributors”
attribution and notice of the ODbL terms.

## 12. Internal operations direction

Django Admin is the initial internal interface. It should make the current
workflow inspectable and provide review or correction actions as those
capabilities are implemented.

Prefer standard Admin behavior until a demonstrated workflow needs a custom
interface.

Long-running ingestion work belongs outside public request handlers. Job
execution should isolate failures, support safe reruns, and expose enough state
for troubleshooting. Scheduling and more advanced queue infrastructure remain
implementation decisions until required.

## 13. Security and privacy

- Keep secrets and source sessions outside version control.
- Treat raw content, extracted URLs, and model output as untrusted.
- Require authentication for internal administration.
- Expose only intended data through discovery APIs.
- Avoid collecting personal schedules, course data, or precise user location
  during the initial product.
- Review source access rules and provider terms before scheduled or public use.
- Do not expose the personal deployment publicly before the release gate.

The eventual public authentication, rate-limiting, and abuse-prevention design
should be decided during public-readiness work.

## 14. Testing and verification

Testing should follow implemented behavior and risk. Important areas include:

- Domain constraints and workflow decisions
- Ingestion reruns and failure recovery
- Source adapters using saved or mocked inputs
- Candidate interpretation and validation cases
- Deduplication decisions, false matches, revisions, reruns, and stale writes
- API visibility, filters, and spatial queries
- Web map/list synchronization and detail rendering
- Critical end-to-end discovery paths

Ordinary automated tests should not depend on live provider calls. Bugs found in
real ingestion should become reproducible fixtures or focused test cases when
the source material can be retained appropriately.

Schema changes require migrations. Public API changes require regenerated
OpenAPI and client artifacts. Repository checks should remain runnable through
the documented root commands. Before the Milestone 10 durability boundary,
migrations need not preserve disposable rows from older development versions,
but they must produce the intended schema and required reproducible setup from
a clean database. From Milestone 10 onward, migrations and data changes must also
preserve or explicitly transform retained personal-use state.

## 15. Deferred capabilities

The [business requirements](BUSINESS_REQUIREMENTS.md) own deferred product scope.
Corresponding technical infrastructure, including dedicated search, distributed services,
streaming, and public hosting, remains deferred until an approved capability
demonstrates the need.

## 16. Pending decisions

The [implementation plan](IMPLEMENTATION_PLAN.md) records milestone sequencing
and decision checkpoints.
Important technical outcomes return here only after implementation and
verification, expressed as current behavior or an explicit guardrail rather
than as an assumed permanent mechanism.
