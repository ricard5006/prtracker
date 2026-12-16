from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .services import get_or_create_profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    get_or_create_profile(instance)
