from django.core.management.base import BaseCommand, CommandError

from organizers.catalog import sync_catalog


class Command(BaseCommand):
    help = "Load the reviewed organizer seed into the database."

    def handle(self, *args, **options):
        try:
            count = sync_catalog()
        except ValueError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS(f"Synchronized {count} organizer records."))
