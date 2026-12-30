from django.core.management.base import BaseCommand, CommandError

from apps.jobs.models import JobSource
from apps.jobs.services import CollectedTooRecently, collect_source


class Command(BaseCommand):
    help = "Collect jobs from every active source. Safe to run on a schedule."

    def add_arguments(self, parser):
        parser.add_argument("--source", help="Collect only the source with this slug")
        parser.add_argument("--force", action="store_true", help="Ignore the minimum time between collections")

    def handle(self, *args, source=None, force=False, **options):
        sources = JobSource.objects.filter(is_active=True)
        if source:
            sources = sources.filter(slug=source)
        if not sources:
            raise CommandError("No matching active job sources. Add one in Settings or run add_starter_sources.")

        failed = []
        for item in sources:
            try:
                collect_source(item, force=force)
            except CollectedTooRecently as exc:
                self.stdout.write(f"{item.slug}: skipped. {exc}")
                continue
            counts = ", ".join(f"{number} {name}" for name, number in item.last_result.items() if number)
            self.stdout.write(f"{item.slug}: {counts or 'no jobs'}")
            if item.last_error:
                failed.append(item.slug)
                self.stderr.write(f"{item.slug}: {item.last_error}")
        if failed:
            raise CommandError(f"Could not fully collect: {', '.join(failed)}")
