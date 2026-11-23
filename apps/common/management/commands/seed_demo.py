"""Dev/UAT only: create a realistic demo dataset through the real services.

    python manage.py seed_demo            # idempotent: skips if the demo operator exists
    python manage.py seed_demo --reset    # delete the demo users' data first

Accounts (password for all: Demo-Passw0rd!):
    admin     +243900000001
    operator  +243900000002   (ABC Transport, approved, Goma <-> Kigali)
    agent     +243900000003   (scans tickets for ABC Transport)
    customer  +243900000004
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test.utils import override_settings
from django.utils import timezone

PASSWORD = "Demo-Passw0rd!"
PHONES = {
    "admin": "+243900000001",
    "operator": "+243900000002",
    "agent": "+243900000003",
    "customer": "+243900000004",
}
EXTRA_PHONES = ["+250780000005"]  # pending operator
LAYOUT_20 = [["1", "2", None, "3", "4"], ["5", "6", None, "7", "8"], ["9", "10", None, "11", "12"],
             ["13", "14", None, "15", "16"], ["17", "18", None, "19", "20"]]  # fmt: skip


class Command(BaseCommand):
    help = "Create demo users, an operator with vehicles/drivers/trips, bookings and reviews."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Remove previous demo data first.")
        parser.add_argument("--force", action="store_true", help="Allow when DEBUG is False.")

    def handle(self, *args, reset=False, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("Refusing to seed demo data with DEBUG=False (use --force).")
        if settings.PAYMENT_PROVIDER != "mock":
            raise CommandError("seed_demo needs PAYMENT_PROVIDER=mock.")
        User = get_user_model()
        if reset:
            self._reset(User)
        if User.objects.filter(phone_number=PHONES["operator"]).exists():
            self.stdout.write("Demo data already present (use --reset to recreate).")
            return
        # Run tasks inline (payouts, notifications) so the data is complete without a worker.
        with override_settings(CELERY_TASK_ALWAYS_EAGER=True), transaction.atomic():
            self._seed(User)
        self.stdout.write(self.style.SUCCESS("Demo data created."))
        for role, phone in PHONES.items():
            self.stdout.write(f"  {role:9} {phone}  /  {PASSWORD}")

    # ------------------------------------------------------------------
    def _reset(self, User):
        from django.db.models.deletion import ProtectedError

        from apps.audit.models import AuditLog
        from apps.bookings.models import Booking
        from apps.payments.models import OperatorLedgerEntry, Payment, Payout, WebhookEvent
        from apps.ratings.models import Review
        from apps.refunds.models import Refund
        from apps.ticketing.models import Ticket
        from apps.trips.models import Trip

        users = User.objects.filter(phone_number__in=[*PHONES.values(), *EXTRA_PHONES])
        bookings = Booking.objects.filter(customer__in=users) | Booking.objects.filter(
            trip__operator__user__in=users
        )
        with transaction.atomic():
            AuditLog.objects.filter(actor__in=users).delete()
            OperatorLedgerEntry.objects.filter(operator__user__in=users).delete()
            Review.objects.filter(booking__in=bookings).delete()
            Ticket.objects.filter(booking__in=bookings).delete()
            Refund.objects.filter(booking__in=bookings).delete()
            Payout.objects.filter(booking__in=bookings).delete()
            refs = list(
                Payment.objects.filter(booking__in=bookings).values_list("reference", flat=True)
            )
            WebhookEvent.objects.filter(payload__reference__in=refs).delete()
            Payment.objects.filter(booking__in=bookings).delete()
            bookings.delete()
            Trip.objects.filter(operator__user__in=users).delete()
            try:
                users.delete()
            except ProtectedError as exc:  # pragma: no cover - defensive
                raise CommandError(f"Could not reset demo data: {exc}") from None
        self.stdout.write("Previous demo data removed.")

    def _seed(self, User):
        from apps.bookings import services as bookings
        from apps.fleet import services as fleet
        from apps.fleet.models import Driver, VehicleType
        from apps.geo.models import City, Country, Currency, ExchangeRate
        from apps.operators import services as operators
        from apps.operators.models import Operator, OperatorDocument
        from apps.payments import services as payments
        from apps.payments.providers import WebhookEventData
        from apps.ratings.services import create_review
        from apps.refunds.services import request_refund
        from apps.routing.models import Route
        from apps.trips import services as trips
        from apps.trips.models import Trip

        mk = User.objects.create_user
        admin = mk(phone_number=PHONES["admin"], full_name="Demo Admin", password=PASSWORD,
                   role="ADMIN", email="admin@demo.easytrip.africa", is_staff=True)  # fmt: skip
        op_user = mk(phone_number=PHONES["operator"], full_name="Jean Mukendi", password=PASSWORD,
                     role="OPERATOR")  # fmt: skip
        agent = mk(phone_number=PHONES["agent"], full_name="Grace Uwase", password=PASSWORD,
                   role="AGENT")  # fmt: skip
        customer = mk(phone_number=PHONES["customer"], full_name="Ariel Aganze", password=PASSWORD,
                      email="ariel@demo.easytrip.africa")  # fmt: skip
        for user in (admin, op_user, agent, customer):
            user.phone_verified = True
            user.save(update_fields=["phone_verified"])

        drc = Country.objects.get(code="CD")
        operator = Operator.objects.create(
            user=op_user,
            operator_type=Operator.Type.COMPANY,
            legal_name="ABC Transport Ltd",
            display_name="ABC Transport",
            country=drc,
            address="Avenue du Lac 12, Goma",
            contact_email="contact@abc-transport.example",
            contact_phone=PHONES["operator"],
        )
        OperatorDocument.objects.create(
            operator=operator, document_type="BUSINESS_REGISTRATION", file="demo/rccm.pdf"
        )
        operators.add_payout_account(
            operator=operator,
            provider="MPESA",
            msisdn=PHONES["operator"],
            account_name="ABC Transport Ltd",
            currency=Currency.objects.get(code="USD"),
            is_default=True,
        )
        operators.submit_operator_for_review(operator=operator)
        operators.approve_operator(operator=operator, admin=admin)
        operators.add_agent(operator=operator, phone_number=PHONES["agent"], added_by=op_user)

        # A second operator still waiting for review (fills the admin queue).
        pending_user = mk(phone_number="+250780000005", full_name="Eric Habimana",
                          password=PASSWORD, role="OPERATOR")  # fmt: skip
        pending = Operator.objects.create(
            user=pending_user,
            operator_type=Operator.Type.INDIVIDUAL,
            legal_name="Eric Habimana",
            display_name="Kivu Express",
            country=Country.objects.get(code="RW"),
            contact_phone="+250780000005",
        )
        OperatorDocument.objects.create(
            operator=pending, document_type="NATIONAL_ID", file="demo/id.pdf"
        )
        operators.add_payout_account(
            operator=pending,
            provider="MTN_MOMO",
            msisdn="+250780000005",
            account_name="Eric Habimana",
            currency=Currency.objects.get(code="RWF"),
        )
        operators.submit_operator_for_review(operator=pending)

        bus = fleet.create_vehicle(
            operator=operator,
            vehicle_type=VehicleType.objects.get(code="BUS"),
            brand="Yutong",
            model_name="ZK6122",
            registration_number=f"ABC-{uuid4().hex[:3].upper()}",
            capacity=20,
            amenities=["AC", "USB", "WIFI"],
            seat_selection_mode="FREE",
        )
        fleet.configure_seats(vehicle=bus, layout=LAYOUT_20)
        bus.is_verified = True
        bus.save(update_fields=["is_verified"])
        van = fleet.create_vehicle(
            operator=operator,
            vehicle_type=VehicleType.objects.get(code="MINIBUS"),
            brand="Toyota",
            model_name="Hiace",
            registration_number=f"ABC-{uuid4().hex[:3].upper()}",
            capacity=14,
            amenities=["AC"],
        )
        driver = Driver.objects.create(operator=operator, full_name="Patrick Bahati",
                                       phone_number="+243990001111", license_number="CD-DL-55120",
                                       license_expiry=timezone.localdate() + timedelta(days=400))  # fmt: skip
        Driver.objects.create(operator=operator, full_name="Moise Kabila", license_number="CD-DL-11873",
                              license_expiry=timezone.localdate() - timedelta(days=10))  # fmt: skip

        goma, kigali = City.objects.get(name="Goma"), City.objects.get(name="Kigali")
        out = Route.objects.create(operator=operator, origin=goma, destination=kigali,
                                   estimated_duration_minutes=210)  # fmt: skip
        back = Route.objects.create(operator=operator, origin=kigali, destination=goma,
                                    estimated_duration_minutes=210)  # fmt: skip
        usd = Currency.objects.get(code="USD")
        ExchangeRate.objects.get_or_create(
            base=usd,
            quote=Currency.objects.get(code="RWF"),
            defaults={"rate": Decimal("1300"), "effective_at": timezone.now()},
        )

        now = timezone.now().replace(minute=0, second=0, microsecond=0)

        def trip(route, vehicle, days, hour, price, publish=True):
            dep = (now + timedelta(days=days)).replace(hour=hour)
            t = trips.create_trip(operator=operator, route=route, vehicle=vehicle, driver=driver,
                                  departure_datetime=dep, arrival_datetime=dep + timedelta(hours=3, minutes=30),
                                  price=Decimal(price), currency=usd)  # fmt: skip
            return trips.publish_trip(trip=t) if publish else t

        def pay(t, seat, name):
            booking = bookings.create_booking(
                customer=customer, trip=t, passengers=[{"full_name": name, "seat_number": seat}]
            )
            payment = payments.initiate_payment(
                booking=booking, network="MPESA", msisdn=PHONES["customer"]
            )
            payments.process_webhook(
                provider_name="mock",
                data=WebhookEventData(event_id=f"seed-{uuid4().hex}", kind="payment",
                                      reference=payment.reference, status="SUCCESS"),
            )  # fmt: skip
            booking.refresh_from_db()
            return booking

        upcoming = trip(out, bus, 2, 7, "20.00")
        for seat, name in (("1", "Ariel Aganze"), ("2", "Neema Aganze"), ("14", "Joel Mapendo")):
            pay(upcoming, seat, name)
        refunded = pay(upcoming, "7", "Sarah Kahindo")
        request_refund(booking=refunded, reason="Change of plans")
        trip(back, bus, 3, 14, "20.00")
        trip(out, van, 2, 10, "15.00")
        trip(out, bus, 6, 7, "20.00", publish=False)  # a draft

        # A trip that already ran, with reviews.
        past = trip(out, bus, 1, 7, "20.00")
        reviewed = [pay(past, s, n) for s, n in (("3", "Ariel Aganze"), ("4", "Neema Aganze"))]
        Trip.objects.filter(pk=past.pk).update(
            departure_datetime=now - timedelta(days=2),
            arrival_datetime=now - timedelta(days=2) + timedelta(hours=3, minutes=30),
        )
        past.refresh_from_db()
        trips.complete_trip(trip=past)
        create_review(customer=customer, booking=reviewed[0], overall_rating=5, punctuality_rating=4,
                      service_rating=5, vehicle_rating=5, comment="Clean bus, left on time. Recommended!")  # fmt: skip
        create_review(customer=customer, booking=reviewed[1], overall_rating=4, punctuality_rating=3,
                      service_rating=4, comment="Good trip, a bit late at the border.")  # fmt: skip
