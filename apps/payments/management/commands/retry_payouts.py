from django.core.management.base import BaseCommand

from apps.payments.services import retry_failed_payouts


class Command(BaseCommand):
    help = "Re-attempt all failed operator payouts."

    def handle(self, *args, **options):
        count = retry_failed_payouts()
        self.stdout.write(self.style.SUCCESS(f"Retried {count} payout(s)."))
