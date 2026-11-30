from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, raw=False, using=None, **kwargs):
    if not raw:
        Profile.objects.using(using).get_or_create(user_id=instance.pk)
