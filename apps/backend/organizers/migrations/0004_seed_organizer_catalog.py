from django.db import migrations


def seed_organizers(apps, schema_editor):
    from organizers.catalog import sync_catalog

    sync_catalog(apps=apps, using=schema_editor.connection.alias)


class Migration(migrations.Migration):
    dependencies = [("organizers", "0003_organizer_catalog_identity")]

    operations = [migrations.RunPython(seed_organizers, migrations.RunPython.noop)]
