"""Check organizer identities proposed by the model and retain source wording."""

import re

from events.models import EventOrganizer
from organizers.models import Organizer

from ingestion.canonicalization.decisions.grounding import flag_source_excerpt
from ingestion.canonicalization.normalization import normalize_match_text
from ingestion.contracts import ObjectOperation, OrganizerField

UNCERTAIN_WORDING = re.compile(r"\b(?:may|might|could|possibly|if)\b")


class OrganizerEvidence:
    def __init__(self, candidate, raw_document):
        self.document = raw_document or {}
        self.text = normalize_match_text(self.document.get("text") or "")
        self.source_organizer_id = candidate.source_representation.source.organization_id
        self.names = {}
        self.ids_by_name = {}
        for organizer in Organizer.objects.prefetch_related("aliases"):
            names = {organizer.name, *(alias.name for alias in organizer.aliases.all())}
            normalized = {normalize_match_text(name) for name in names if name.strip()}
            self.names[organizer.pk] = normalized
            for name in normalized:
                self.ids_by_name.setdefault(name, set()).add(organizer.pk)

    def contains(self, excerpt):
        return bool(excerpt and excerpt.strip() and normalize_match_text(excerpt) in self.text)

    @staticmethod
    def mentions_name(wording, name):
        return bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", wording))

    def supports(self, organizer_id, name, excerpt):
        if organizer_id not in self.names or not self.contains(excerpt):
            return False
        if name and name.strip():
            normalized = normalize_match_text(name)
            return self.ids_by_name.get(normalized) == {organizer_id} and self.mentions_name(
                normalize_match_text(excerpt), normalized
            )
        return (
            organizer_id == self.source_organizer_id
            and "forwarded_from" in self.document
            and self.document["forwarded_from"] is None
            and any(
                self.mentions_name(normalize_match_text(excerpt), word)
                for word in ("we", "our", "us")
            )
        )

    def supports_removal(self, current, excerpt):
        if not self.contains(excerpt):
            return False
        names = {
            name
            for name in self.names.get(current.organizer_id, ())
            if self.ids_by_name[name] == {current.organizer_id}
        }
        if current.raw_name:
            raw_name = normalize_match_text(current.raw_name)
            raw_name_ids = self.ids_by_name.get(raw_name, set())
            if not raw_name_ids or raw_name_ids == {current.organizer_id}:
                names.add(raw_name)
        wording = normalize_match_text(excerpt)
        return not UNCERTAIN_WORDING.search(wording) and any(
            self.mentions_name(wording, name) for name in names if name
        )

    def supports_raw_name(self, name):
        if not name:
            return False
        if "text" not in self.document:
            return True
        return self.mentions_name(self.text, normalize_match_text(name))


def organizer_review_flag(path, name, organizer_id, excerpt):
    return {
        "code": "ORGANIZER_ID_MISSING" if organizer_id is None else "ORGANIZER_ID_UNSUPPORTED",
        "path": path,
        "message": "The organizer mention has no supported registry ID.",
        "raw_name": name,
        "source_excerpt": excerpt,
        "suggested_organizer_id": organizer_id,
    }


def _checked_add_organizers(values, check):
    organizers = []
    seen_ids = set()
    seen_names = set()
    for index, value in enumerate(values):
        if not check(value, f"add_event.organizers.{index}"):
            continue
        if value.organizer_id is not None:
            if value.organizer_id in seen_ids:
                continue
            seen_ids.add(value.organizer_id)
        else:
            name = normalize_match_text(value.raw_name)
            if name in seen_names:
                continue
            seen_names.add(name)
        organizers.append(value)
    return organizers


def check_draft_organizers(proposal, candidate_organizers, *, source_text: str):
    """Check references and quotes while retaining the model's interpretations."""
    flags = []
    proposed_values = (
        proposal.add_event.organizers
        if proposal.add_event
        else [change.value for change in proposal.organizer_changes if change.value is not None]
    )
    supplied_ids = {item.organizer_id for item in proposed_values} | {
        item.suggested_organizer_id for item in candidate_organizers
    }
    existing_ids = set(Organizer.objects.filter(pk__in=supplied_ids).values_list("pk", flat=True))

    def flag_quote(path, excerpt):
        flag_source_excerpt(
            flags, source_text=source_text, excerpt=excerpt, path=f"{path}.source_excerpt"
        )

    def check_evidence(path, name, organizer_id, excerpt):
        flag_quote(path, excerpt)
        if organizer_id in existing_ids:
            return organizer_id
        flag = organizer_review_flag(path, name, organizer_id, excerpt)
        flag["message"] = "The organizer mention has no usable registry ID."
        flags.append(flag)
        return None

    def check_add(value, path, excerpt=None):
        value.raw_name = (value.raw_name or "").strip()
        value.organizer_id = check_evidence(
            path, value.raw_name, value.organizer_id, value.source_excerpt or excerpt
        )
        return bool(value.raw_name or value.organizer_id is not None)

    if proposal.add_event:
        proposal.add_event.organizers = _checked_add_organizers(proposed_values, check_add)
        return flags

    def check_update(change, current, path):
        value = change.value
        changes_id = OrganizerField.ORGANIZER_ID in change.changed_fields
        changes_name = OrganizerField.RAW_NAME in change.changed_fields
        supplied_name = (value.raw_name or "").strip()
        chosen_id = value.organizer_id if changes_id else current.organizer_id
        changes_link = chosen_id != current.organizer_id
        raw_name = supplied_name if changes_name or changes_link else current.raw_name
        if current.organizer_id is None:
            replacement = normalize_match_text(raw_name) != normalize_match_text(current.raw_name)
        else:
            replacement = changes_link
        if replacement:
            flag_quote(path, change.source_excerpt)

        checked_id = check_evidence(
            f"{path}.value", raw_name, chosen_id, value.source_excerpt or change.source_excerpt
        )
        if checked_id is None and not raw_name:
            return False
        if changes_id:
            value.organizer_id = checked_id
        if changes_link and not changes_name:
            change.changed_fields.append(OrganizerField.RAW_NAME)
        value.raw_name = raw_name
        return True

    existing = {
        row.pk: row
        for row in EventOrganizer.objects.filter(
            event_id=proposal.target_event_id,
            pk__in=[change.id for change in proposal.organizer_changes],
        )
    }
    existing_ids.update(
        row.organizer_id for row in existing.values() if row.organizer_id is not None
    )
    changes = []
    for index, change in enumerate(proposal.organizer_changes):
        path = f"organizer_changes.{index}"
        value = change.value
        if change.operation == ObjectOperation.ADD and value is not None:
            if check_add(value, f"{path}.value", change.source_excerpt):
                changes.append(change)
            continue

        current = existing.get(change.id)
        if current is None:
            changes.append(change)  # Ownership and operation shape are validated separately.
            continue
        if change.operation == ObjectOperation.REMOVE:
            flag_quote(path, change.source_excerpt)
        elif value is not None and {
            OrganizerField.ORGANIZER_ID,
            OrganizerField.RAW_NAME,
        }.intersection(change.changed_fields):
            if not check_update(change, current, path):
                continue
        changes.append(change)
    proposal.organizer_changes = changes

    handled_names = {normalize_match_text(value.raw_name or "") for value in proposed_values}
    handled_ids = {value.organizer_id for value in proposed_values}
    for index, item in enumerate(candidate_organizers):
        if item.name and normalize_match_text(item.name) in handled_names:
            continue
        if not item.name and item.suggested_organizer_id in handled_ids:
            continue
        check_evidence(
            f"candidate.organizers.{index}",
            item.name,
            item.suggested_organizer_id,
            item.source_excerpt,
        )
    return flags


def check_proposal_organizers(proposal, evidence):
    flags = []

    def check(value, path):
        organizer_id = value.organizer_id
        value.raw_name = (value.raw_name or "").strip()
        if evidence.supports(organizer_id, value.raw_name, value.source_excerpt):
            return True
        flags.append(
            organizer_review_flag(path, value.raw_name, organizer_id, value.source_excerpt)
        )
        value.organizer_id = None
        return evidence.supports_raw_name(value.raw_name)

    if proposal.add_event:
        proposal.add_event.organizers = _checked_add_organizers(
            proposal.add_event.organizers, check
        )

    if not proposal.organizer_changes:
        return flags

    existing = {
        row.pk: row for row in EventOrganizer.objects.filter(event_id=proposal.target_event_id)
    }
    changes = []
    for index, change in enumerate(proposal.organizer_changes):
        path = f"organizer_changes.{index}"
        if change.operation == ObjectOperation.ADD and change.value is not None:
            if check(change.value, path):
                changes.append(change)
            continue

        current = existing.get(change.id)
        replacing = OrganizerField.ORGANIZER_ID in change.changed_fields or (
            current is not None
            and current.organizer_id is None
            and OrganizerField.RAW_NAME in change.changed_fields
        )
        if current is None or not (replacing or change.operation == ObjectOperation.REMOVE):
            changes.append(change)
            continue
        same_identity = (
            replacing
            and change.value is not None
            and change.value.organizer_id is not None
            and change.value.organizer_id == current.organizer_id
        )
        linking_same_mention = (
            replacing
            and current.organizer_id is None
            and change.value is not None
            and bool(change.value.raw_name)
            and normalize_match_text(change.value.raw_name)
            == normalize_match_text(current.raw_name)
        )
        if not (
            same_identity
            or linking_same_mention
            or evidence.supports_removal(current, change.source_excerpt)
        ):
            flags.append(
                {
                    "code": "ORGANIZER_CHANGE_UNSUPPORTED",
                    "path": path,
                    "message": "The excerpt does not support removing or replacing this organizer.",
                    "source_excerpt": change.source_excerpt,
                    "organizer_id": current.organizer_id,
                }
            )
            continue
        if change.operation == ObjectOperation.REMOVE or (
            change.value is not None and check(change.value, path)
        ):
            if replacing and OrganizerField.RAW_NAME not in change.changed_fields:
                change.changed_fields.append(OrganizerField.RAW_NAME)
            changes.append(change)

    proposal.organizer_changes = changes
    return flags
