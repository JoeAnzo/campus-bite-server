from allauth.account.signals import user_signed_up
from allauth.socialaccount.models import SocialAccount
from django.dispatch import receiver
from .models import UserProfile

@receiver(user_signed_up)
def populate_google_avatar(request, user, **kwargs):
    social_account = SocialAccount.objects.filter(user=user,provider='google').first()
    if social_account:
        picture = social_account.extra_data.get('picture')

        if picture:
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if not profile.avatar_url:
                profile.avatar_url = picture
                profile.save(update_fields=['avatar_url'])
