from django.core.management.base import BaseCommand

from apps.bookings.services import expire_stale_bookings


class Command(BaseCommand):
    help = "Mark PENDING bookings whose hold window has lapsed as EXPIRED."

    def handle(self, *args, **options):
        count = expire_stale_bookings()
        self.stdout.write(self.style.SUCCESS(f"Expired {count} stale booking(s)."))
