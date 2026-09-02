from django.dispatch import Signal

booking_confirmed = Signal()  # kwargs: booking
booking_cancelled = Signal()  # kwargs: booking
