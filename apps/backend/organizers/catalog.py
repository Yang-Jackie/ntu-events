"""Load and synchronize the version-controlled organizer seed."""

import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from django.apps import apps as django_apps
from django.db import transaction

from .models import OrganizationType

CATALOG_PATH = Path(__file__).with_name("catalog.json")
OFFICIAL_TYPES = {
    OrganizationType.NTU_CENTRAL_UNIT,
    OrganizationType.NTU_SCHOOL_COLLEGE,
    OrganizationType.NTU_RESEARCH_CENTRE_INSTITUTE,
}


def normalize(value):
    return " ".join(value.split()).casefold()


def load_catalog(path=CATALOG_PATH):
    catalog = json.loads(path.read_text(encoding="utf-8"))
    codes = set()
    names = {}
    for source, url in catalog["sources"].items():
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError(f"Organizer source {source!r} must have a public HTTPS URL.")
    for item in catalog["organizers"]:
        code = item["code"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", code) or len(code) > 100:
            raise ValueError(f"Invalid organizer catalog code: {code!r}.")
        if code in codes:
            raise ValueError(f"Duplicate organizer catalog code: {code!r}.")
        codes.add(code)
        if item["type"] not in OrganizationType.values:
            raise ValueError(f"Unknown organization type for {code!r}.")
        if item["source"] not in catalog["sources"]:
            raise ValueError(f"Missing source for organizer {code!r}.")
        for value in (item["name"], *item.get("aliases", ())):
            name = normalize(value)
            if not name or len(value) > 255:
                raise ValueError(f"Invalid organizer name or alias for {code!r}: {value!r}.")
            if name in names:
                raise ValueError(
                    f"Duplicate organizer name or alias {value!r}: {names[name]}, {code}."
                )
            names[name] = code
    return catalog


def sync_catalog(*, apps=django_apps, using="default"):
    catalog = load_catalog()
    organizer_model = apps.get_model("organizers", "Organizer")
    alias_model = apps.get_model("organizers", "OrganizerAlias")
    organizers = organizer_model.objects.using(using)
    aliases = alias_model.objects.using(using)

    with transaction.atomic(using=using):
        existing = list(organizers.select_for_update().order_by("pk"))
        by_code = {row.catalog_code: row for row in existing if row.catalog_code}
        by_name = defaultdict(list)
        for row in existing:
            by_name[normalize(row.name)].append(row)
        for item in catalog["organizers"]:
            code = item["code"]
            name = item["name"]
            kind = item["type"]
            normalized = normalize(name)
            organizer = by_code.get(code)
            other_rows = [row for row in by_name[normalized] if row != organizer]
            if organizer is None and len(other_rows) == 1:
                row = other_rows[0]
                if row.catalog_code is None and row.organization_type in (None, "", kind):
                    organizer = row
                    other_rows = []
            if other_rows:
                raise ValueError(
                    f"Organizer catalog name {name!r} conflicts with existing records."
                )
            fields = {
                "catalog_code": code,
                "name": name,
                "normalized_name": normalized,
                "organization_type": kind,
                "school_or_unit": item.get("unit", organizer.school_or_unit if organizer else ""),
                "is_official": kind in OFFICIAL_TYPES,
                "source_url": catalog["sources"][item["source"]],
            }
            if organizer is None:
                organizer = organizers.create(**fields)
            else:
                changed = []
                for field, value in fields.items():
                    if getattr(organizer, field) != value:
                        setattr(organizer, field, value)
                        changed.append(field)
                if changed:
                    organizer.save(using=using, update_fields=[*changed, "updated_at"])
            existing_aliases = {
                normalize(value)
                for value in aliases.filter(organizer=organizer).values_list("name", flat=True)
            }
            for alias in item.get("aliases", ()):
                if normalize(alias) not in existing_aliases:
                    aliases.get_or_create(organizer=organizer, name=alias)
    return len(catalog["organizers"])
