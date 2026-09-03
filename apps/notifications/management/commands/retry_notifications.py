from django.core.management.base import BaseCommand

from apps.notifications.services import retry_failed_notifications


class Command(BaseCommand):
    help = "Re-attempt all failed notifications."

    def handle(self, *args, **options):
        count = retry_failed_notifications()
        self.stdout.write(self.style.SUCCESS(f"Retried {count} notification(s)."))
