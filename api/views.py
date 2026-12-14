from django.shortcuts import render
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import SocialLoginView
import os
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

load_dotenv()

class GoogleLogin(SocialLoginView):
    adapter_class = GoogleOAuth2Adapter
    client_class = OAuth2Client

    @property
    def callback_url(self):
        frontend_url = os.getenv('FRONTEND_URL')
        if not frontend_url:
            raise ImproperlyConfigured(
                'Set FRONTEND_URL to the deployed frontend origin before using Google sign-in.'
            )
        return f"{frontend_url.rstrip('/')}/api/auth/google/callback"
