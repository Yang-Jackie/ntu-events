import pytest
from organizers.catalog import load_catalog, sync_catalog
from organizers.models import Organizer
from sources.models import Source, SourceType


@pytest.mark.django_db
def test_organizer_seed_loads_from_migrations_and_resync_keeps_ids():
    catalog = load_catalog()
    rows = Organizer.objects.filter(catalog_code__isnull=False)
    before = dict(rows.values_list("catalog_code", "pk"))
    manual = Organizer.objects.create(name="Manual Organizer", normalized_name="manual organizer")
    scds = rows.get(catalog_code="ntu-students-computing-and-data-science-club")
    scds.aliases.create(name="Owner-reviewed local spelling")

    assert len(before) == len(catalog["organizers"])
    assert sync_catalog() == len(before)
    assert dict(rows.values_list("catalog_code", "pk")) == before
    assert scds.aliases.filter(name="SCDS Club").exists()
    assert scds.aliases.filter(name="Owner-reviewed local spelling").exists()
    assert Organizer.objects.filter(pk=manual.pk, catalog_code__isnull=True).exists()


@pytest.mark.django_db
def test_sync_adopts_a_compatible_existing_row_and_preserves_its_links():
    organizer = Organizer.objects.get(catalog_code="ntu-library")
    organizer.catalog_code = None
    organizer.website_url = "https://www.ntu.edu.sg/education/libraries"
    organizer.school_or_unit = "Library Services"
    organizer.save(update_fields=["catalog_code", "website_url", "school_or_unit"])
    source = Source.objects.create(
        name="Library test source", source_type=SourceType.OTHER, organization=organizer
    )

    sync_catalog()
    organizer.refresh_from_db()
    source.refresh_from_db()

    assert organizer.catalog_code == "ntu-library"
    assert organizer.school_or_unit == "Library Services"
    assert organizer.website_url == "https://www.ntu.edu.sg/education/libraries"
    assert source.organization_id == organizer.pk
