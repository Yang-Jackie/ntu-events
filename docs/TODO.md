# Engineering concerns

This is a short list of known implementation concerns, not a second roadmap.
Milestone ownership and completion status belong in the
[implementation plan](IMPLEMENTATION_PLAN.md).

## Discovery result coverage (Milestone 8)

`apps/web/app/page.tsx` builds filter choices from the first unfiltered API page
and map markers from the displayed filtered page. The API returns 50 Events per
page, so available filter values and map coverage can be incomplete. Decide how
results, markers, counts, and filters represent the agreed search scope; verify
that behavior across page boundaries rather than implying complete coverage.

## Time and registration discovery (Milestone 8, if selected)

The list API filters by date, not minute/hour windows, so it cannot answer "what
is on now". `registration_open` finds sign-ups that are not known to be closed,
as defined in the
[technical specification](TECHNICAL_SPECIFICATION.md#10-current-api-and-web-behavior);
sources rarely say when a sign-up closes, so present it as likely open. Avoid
inferring that an event is ongoing from a partial schedule.

Events with no session, such as recruitment, sort last and disappear when a date
filter applies, including the default "from today". The prototype shows them only
under open sign-ups or with past events included. Decide where they belong, and
whether to order them by deadline.

## Event labels changed (Milestone 8)

The API replaced `formats`, `purposes`, and `audiences` with `categories` and
`perks`, shortened `topics`, and added `price`. `audience_notes` now says who can
go. `image_reference`, `capacity_status`, `registration_type`, and the
registration's `time_precision` are gone. Designs built on the old fields need
updating. [Business requirements](BUSINESS_REQUIREMENTS.md#5-discovery-experience)
list the labels; a suggested filter row is Free food, Learn, Compete, Career,
Fun, Apply & Join, and Community, with the rest under "More".

## Session names on cards (Milestone 8)

An Event can hold several sessions that share one sign-up. For example, SheLearns
is one Event with three workshops, so a card with only the Event title hides "AI
Agents with OpenAI". Each session has an optional name in `label`. The detail page
shows it, but `apps/web/components/event-card.tsx` does not. For an Event with
several sessions, show the name of the session whose date the card shows, and
leave it out when `label` is empty.

## Organizer byline (Milestone 8)

`apps/web/components/event-card.tsx` and `apps/web/app/events/[id]/page.tsx`
show the main organizer (`is_primary`) and, when none is marked, fall back to
the first organizer listed. That first entry can be a sponsor, partner, or
exhibitor, so the page can credit a group that does not run the event.

Show "By X" only for the organizer with `is_primary: true`. When there is none,
leave the byline out. Many Events have no main organizer, so cards and detail
pages need to look right without one. The detail page can still list the other
organizers with their `role`, for example "Sponsor".

## Duplicate Events (Milestone 10)

In the import of 26 December 2026, 2 of 158 Events were clear duplicates:

- **CCDS Unplugged:** one post held the carnival and its performer recruitment.
  When matching the carnival, the model reasoned about the recruitment instead and
  created a second Event with the same title and date.
- **Technology in Business recruitment:** a follow-up a week later used only the
  abbreviation "TiB", so the first Event was not shortlisted.

A check for an ADD with the same title and date as an existing Event would catch
the first kind without a model call. Until then, delete duplicates in Admin.

## Updates rejected over one time value (Milestone 10)

One invalid value in a change to an existing session still rejects the whole
UPDATE. The same import rejected 3 updates this way: two polling deadlines with a
closing time but no start time, and times added to a date-only session. The plans
stay in Admin for repair. Consider leaving out or correcting only the invalid time
fields, as the backend already does for new sessions.

## Events without an organizer (Milestone 10)

The same import left 48 of 158 Events without an organizer. Some posts name none,
but others make it clear, such as the Tencent Cloud Hackathon. Measure how many are
avoidable before changing the organizer rule. Adding "MLDA Academics" as an alias
of the MLDA lab would link several workshops.

## Posts that produce nothing (Milestone 10)

Extraction returned nothing for the first Cisco Connect announcement, although it
gave a date, a place, and how to apply. A repost created the Event, but in daily use
each post is normally extracted once. Consider flagging a post that passes screening
as an event and yields no candidate, so that it can be checked or retried.

## Telegram client and session lifecycle (Milestone 10)

The worker currently rebuilds the underlying Telethon client for each job, and
separate commands can touch the same saved session file. Decide and test a
resource-lifetime and mutual-exclusion approach that works for the worker,
login, channel discovery, and inline troubleshooting paths.

## Source revisions and older Telegram edits (Milestone 10)

When edited content is fetched, its changed content produces a new raw document,
extraction, and candidate observation that now enters matching and
canonicalization. Normal Telegram retrieval revisits only a bounded overlap, so
edits older than that window may not be observed. Broader edit-discovery cadence
belongs to personal-use hardening.

## Django 6 URL form transition (dependency upgrade)

The current Admin tests pass with `RemovedInDjango60Warning` messages because
Django 6 will change the default scheme assumed by form URL fields. Review the
existing URL-entry behavior and opt into the intended scheme explicitly before
upgrading.
