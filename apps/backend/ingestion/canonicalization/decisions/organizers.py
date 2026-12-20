"""Check organizer identities proposed by the model and retain source wording."""

import re

from events.models import EventOrganizer
from organizers.models import Organizer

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
        organizers = []
        seen_ids = set()
        seen_names = set()
        for index, value in enumerate(proposal.add_event.organizers):
            if not check(value, f"add_event.organizers.{index}"):
                continue
            if value.organizer_id is not None:
                if value.organizer_id in seen_ids:
                    continue
                seen_ids.add(value.organizer_id)
            else:
                normalized = normalize_match_text(value.raw_name)
                if normalized in seen_names:
                    continue
                seen_names.add(normalized)
            organizers.append(value)
        proposal.add_event.organizers = organizers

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
