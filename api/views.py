from django.shortcuts import render
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import SocialLoginView
import os
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

load_dotenv()

frontend_url = os.getenv('FRONTEND_URL')
if not frontend_url:
    raise ImproperlyConfigured('Set FRONTEND_URL to the deployed frontend origin.')


class GoogleLogin(SocialLoginView):
    adapter_class = GoogleOAuth2Adapter
    callback_url = f"{frontend_url.rstrip('/')}/api/auth/google/callback"
    client_class = OAuth2Client

