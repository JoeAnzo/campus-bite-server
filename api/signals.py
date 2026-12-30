import logging

from allauth.account.signals import user_signed_up
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.signals import social_account_updated
from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .email import send_welcome_email
from .models import UserProfile

logger = logging.getLogger(__name__)


@receiver(post_save, sender=get_user_model())
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


def _populate_google_avatar(user, picture):
    if not picture:
        return
    profile, _ = UserProfile.objects.get_or_create(user=user)
    if not profile.avatar_url:
        profile.avatar_url = picture
        profile.save(update_fields=["avatar_url"])


@receiver(user_signed_up)
def populate_google_profile_and_send_welcome(request, user, **kwargs):
    social_account = SocialAccount.objects.filter(user=user, provider="google").first()
    if not social_account:
        return

    picture = social_account.extra_data.get("picture")
    _populate_google_avatar(user, picture)

    try:
        send_welcome_email(user)
    except Exception:
        logger.exception("Could not send welcome email for Google user %s", user.pk)


@receiver(social_account_updated)
def update_google_profile_avatar(request, sociallogin, **kwargs):
    if sociallogin.account.provider == "google":
        _populate_google_avatar(
            sociallogin.user,
            sociallogin.account.extra_data.get("picture"),
        )
