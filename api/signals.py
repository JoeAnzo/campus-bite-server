import logging

from allauth.account.signals import user_signed_up
from allauth.socialaccount.models import SocialAccount
from django.dispatch import receiver

from .email import send_welcome_email
from .models import UserProfile

logger = logging.getLogger(__name__)


@receiver(user_signed_up)
def populate_google_profile_and_send_welcome(request, user, **kwargs):
    social_account = SocialAccount.objects.filter(user=user, provider="google").first()
    if not social_account:
        return

    picture = social_account.extra_data.get("picture")
    if picture:
        profile, _ = UserProfile.objects.get_or_create(user=user)
        if not profile.avatar_url:
            profile.avatar_url = picture
            profile.save(update_fields=["avatar_url"])

    try:
        send_welcome_email(user)
    except Exception:
        logger.exception("Could not send welcome email for Google user %s", user.pk)
