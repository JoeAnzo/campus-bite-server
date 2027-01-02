from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    GoogleLogin,
    MarketPriceViewSet,
    ResendEmailOTPView,
    UserProfileView,
    VerifyEmailOTPView,
    RecipeViewSet,
    ShoppingListViewSet,
    PantryItemViewSet,
    csrf_token,
    health_check,
)

router = DefaultRouter()
router.register(r'market-prices',MarketPriceViewSet,basename="market-price")
router.register(r"recipes", RecipeViewSet, basename="recipe")
router.register(r"shopping-list", ShoppingListViewSet, basename="shopping-list")
router.register(r"pantry", PantryItemViewSet, basename="pantry-item")

urlpatterns = [
    # ...
    path('auth/', include('dj_rest_auth.urls')),
    path('auth/registration/', include('dj_rest_auth.registration.urls')),
    path('auth/email/verify/', VerifyEmailOTPView.as_view(), name='email-otp-verify'),
    path('auth/email/resend/', ResendEmailOTPView.as_view(), name='email-otp-resend'),
    path('auth/google/', GoogleLogin.as_view(), name='google_login'),
    path('health/',health_check,name="health-check"),
    path('csrf/', csrf_token, name='csrf-token'),
    path('profile/', UserProfileView.as_view(), name='user-profile'),
    path('',include(router.urls)),
]