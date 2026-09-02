from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Review
from .services import recompute_operator_rating


@receiver(post_save, sender=Review)
def _recompute_on_save(sender, instance, **kwargs):
    recompute_operator_rating(instance.operator_id)


@receiver(post_delete, sender=Review)
def _recompute_on_delete(sender, instance, **kwargs):
    recompute_operator_rating(instance.operator_id)
