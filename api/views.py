import uuid

from django import forms
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import transaction
from django.db.models import Q
from django.db import connections
from django.db.utils import OperationalError
from django.middleware.csrf import get_token
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import viewsets,status,generics
from rest_framework.parsers import MultiPartParser,FormParser,JSONParser
from rest_framework.permissions import IsAuthenticated,AllowAny,IsAuthenticatedOrReadOnly
from rest_framework.decorators import action,api_view,permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from .email import send_email_otp, send_welcome_email
from .models import EmailOTP, MarketPrice, PantryItem, ShoppingListItem, UserProfile, Recipe
from .serializers import (
    EmailOTPResendSerializer,
    EmailOTPVerifySerializer,
    MarketPlaceSerializer,
    UserProfileSerializer,
    RecipeSerializer,
    ShoppingListItemSerializer,
    ShoppingListSyncSerializer,
    PantryItemSerializer,
    resolve_market_price,
)
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import SocialLoginView
from dj_rest_auth.utils import jwt_encode
from dj_rest_auth.jwt_auth import set_jwt_access_cookie, set_jwt_refresh_cookie
from .storage import upload_avatar_to_neon

import os
import logging
import secrets
from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

OTP_MAX_ATTEMPTS = 5


class VerifyEmailOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailOTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        code = serializer.validated_data["code"]

        email_address = EmailAddress.objects.filter(
            email__iexact=email,
            verified=False,
        ).select_related("user").first()
        if not email_address:
            return Response(
                {"detail": "The verification code is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            otp = EmailOTP.objects.select_for_update().filter(
                user=email_address.user,
            ).first()
            if (
                not otp
                or otp.is_expired()
                or otp.attempts >= OTP_MAX_ATTEMPTS
            ):
                return Response(
                    {"detail": "The verification code is invalid or expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not secrets.compare_digest(otp.code, code):
                otp.attempts += 1
                otp.save(update_fields=["attempts"])
                return Response(
                    {"detail": "The verification code is invalid or expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not get_adapter(request._request).confirm_email(
                request._request,
                email_address,
            ):
                return Response(
                    {"detail": "The email address could not be verified."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            otp.delete()

        send_welcome_email(email_address.user)

        access_token, refresh_token = jwt_encode(email_address.user)
        response = Response({"detail": "Email verified successfully."})
        set_jwt_access_cookie(response, access_token)
        set_jwt_refresh_cookie(response, refresh_token)
        return response


class ResendEmailOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailOTPResendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        email_address = EmailAddress.objects.filter(
            email__iexact=email,
            verified=False,
            user__is_active=True,
        ).select_related("user").first()
        if email_address:
            otp = EmailOTP.objects.filter(user=email_address.user).first()
            if otp is None or otp.can_resend():
                send_email_otp(email_address.user)

        return Response(
            {
                "detail": (
                    "If the account is awaiting verification, "
                    "a new code will be sent when eligible."
                )
            }
        )


# SENTRY ERROR TRIGGER TESTER
@api_view(["GET"])
def trigger(request):
    division_by_zero = 1 / 0

@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    health_status = {
        "api":"ok",
        "database":"ok"
    }

    http_status = status.HTTP_200_OK

    try:
        db_conn = connections["default"]
        with db_conn.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except OperationalError as exc:
        logger.error("Health check failed: database unreached", exc_info=exc)
        health_status["database"] = "unavailable"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    return Response(health_status,status=http_status)


@ensure_csrf_cookie
@api_view(["GET"])
@permission_classes([AllowAny])
def csrf_token(request):
    return Response({"csrfToken": get_token(request)})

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

class MarketPriceViewSet(viewsets.ModelViewSet):
    serializer_class = MarketPlaceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        overridden_default_ids = MarketPrice.objects.filter(
            user=user,
            parent_item__isnull = False
        ).values_list('parent_item_id', flat=True)

        queryset = MarketPrice.objects.filter(
            Q(user=user) | (Q(user__isnull=True) & ~Q(id__in=overridden_default_ids))
        )
        search = self.request.query_params.get('search', '').strip()
        category = self.request.query_params.get('category', '').strip().lower()
        if search:
            queryset = queryset.filter(item_name__icontains=search)
        if category and category != 'all':
            queryset = queryset.filter(category=category)
        return queryset.order_by('item_name')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def update(self,request,*args,**kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()

        if instance.user is None:
            with transaction.atomic():
                override, _ = MarketPrice.objects.get_or_create(
                    user=request.user,
                    parent_item=instance,
                    defaults={
                        'item_name': instance.item_name,
                        'category': instance.category,
                        'price': instance.price,
                        'quantity': instance.quantity,
                        'unit': instance.unit,
                        'image_url': instance.image_url,
                        'currency': instance.currency,
                    },
                )
                serializer = self.get_serializer(
                    override, data=request.data, partial=partial
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializer.data)

    def destroy(self,request,*args,**kwargs):
        instance = self.get_object()
        if instance.user is None:
            return Response(
                {"details":"You cannot delete a default market item."},
                status=status.HTTP_403_FORBIDDEN
            )
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)

class UserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser,FormParser,JSONParser]

    def get_object(self):
        profile, _ = UserProfile.objects.get_or_create(user=self.request.user)
        return profile

    def patch(self, request, *args,**kwargs):
        profile = self.get_object()
        avatar_file = request.FILES.get("avatar")

        if avatar_file:
            if avatar_file.size > 5 * 1024 * 1024:
                return Response(
                    {"avatar": ["Image must be 5 MB or smaller."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if avatar_file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
                return Response(
                    {"avatar": ["Choose a JPG, PNG, or WebP image."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                forms.ImageField().clean(avatar_file)
            except ValidationError as exc:
                return Response({"avatar": exc.messages}, status=status.HTTP_400_BAD_REQUEST)

            profile.avatar_url = upload_avatar_to_neon(avatar_file, request.user.id)
            profile.save(update_fields=["avatar_url"])

        return super().patch(request, *args, **kwargs)


class PantryItemViewSet(viewsets.ModelViewSet):
    serializer_class = PantryItemSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return PantryItem.objects.filter(user=self.request.user).order_by('item_name')

    def create(self, request, *args, **kwargs):
        payload = self.get_serializer(data=request.data)
        payload.is_valid(raise_exception=True)
        market_price = payload.validated_data.get('market_price')
        item_name = payload.validated_data.get('item_name', '')
        if not market_price:
            market_price = resolve_market_price(request.user, item_name)
        if market_price:
            item_name = market_price.item_name

        lookup = {'market_price': market_price} if market_price else {'item_name__iexact': item_name}
        defaults = {
            key: value
            for key, value in payload.validated_data.items()
            if key not in {'market_price'}
        }
        defaults['market_price'] = market_price
        defaults['item_name'] = item_name
        pantry_item, _ = PantryItem.objects.update_or_create(
            user=request.user,
            **lookup,
            defaults=defaults,
        )
        return Response(PantryItemSerializer(pantry_item, context={'request': request}).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='restock')
    def restock(self, request, pk=None):
        pantry_item = self.get_object()
        if pantry_item.market_price:
            item_name = pantry_item.market_price.item_name
        else:
            item_name = pantry_item.item_name

        shopping_item = ShoppingListItem.objects.filter(
            user=request.user,
            is_bought=False,
            market_price=pantry_item.market_price,
        ).first() if pantry_item.market_price else ShoppingListItem.objects.filter(
            user=request.user,
            is_bought=False,
            item_name__iexact=item_name,
            market_price__isnull=True,
        ).first()

        estimated_price = pantry_item.price
        if not estimated_price and pantry_item.market_price:
            estimated_price = pantry_item.market_price.price

        if shopping_item:
            shopping_item.item_name = item_name
            shopping_item.market_price = pantry_item.market_price
            shopping_item.quantity = pantry_item.quantity
            shopping_item.unit = pantry_item.unit
            shopping_item.estimated_price = int(estimated_price)
            shopping_item.currency = pantry_item.currency
            shopping_item.save()
        else:
            shopping_item = ShoppingListItem.objects.create(
                client_id=uuid.uuid4(),
                user=request.user,
                market_price=pantry_item.market_price,
                item_name=item_name,
                quantity=pantry_item.quantity,
                unit=pantry_item.unit,
                estimated_price=int(estimated_price),
                currency=pantry_item.currency,
                is_bought=False,
            )

        return Response(ShoppingListItemSerializer(shopping_item, context={'request': request}).data)


class ShoppingListViewSet(viewsets.ModelViewSet):
    serializer_class = ShoppingListItemSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return ShoppingListItem.objects.filter(user=self.request.user).order_by('is_bought', '-created_at')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'], url_path='check-off')
    @transaction.atomic
    def check_off(self, request, pk=None):
        shopping_item = self.get_queryset().filter(Q(id=pk) | Q(client_id=pk)).first()
        if not shopping_item:
            return Response({'detail': 'Shopping item not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not shopping_item.market_price:
            shopping_item.market_price = resolve_market_price(request.user, shopping_item.item_name)

        item_name = shopping_item.market_price.item_name if shopping_item.market_price else shopping_item.item_name
        shopping_item.is_bought = True
        shopping_item.save(update_fields=['is_bought', 'market_price'])

        pantry_item = PantryItem.objects.filter(
            user=request.user,
            market_price=shopping_item.market_price,
        ).first() if shopping_item.market_price else PantryItem.objects.filter(
            user=request.user,
            item_name__iexact=item_name,
            market_price__isnull=True,
        ).first()

        if pantry_item:
            pantry_item.market_price = shopping_item.market_price
            pantry_item.item_name = item_name
            pantry_item.status = 'plenty'
            pantry_item.quantity = shopping_item.quantity
            pantry_item.unit = shopping_item.unit
            pantry_item.price = shopping_item.estimated_price
            pantry_item.currency = shopping_item.currency
            pantry_item.save()
        else:
            pantry_item = PantryItem.objects.create(
                user=request.user,
                market_price=shopping_item.market_price,
                item_name=item_name,
                status='plenty',
                quantity=shopping_item.quantity,
                unit=shopping_item.unit,
                price=shopping_item.estimated_price,
                currency=shopping_item.currency,
            )

        return Response({
            'shopping_item': ShoppingListItemSerializer(shopping_item, context={'request': request}).data,
            'pantry_item': PantryItemSerializer(pantry_item, context={'request': request}).data,
        })

    @action(detail=False, methods=['post'], url_path='sync')
    def sync(self, request):
        payload = ShoppingListSyncSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        for item in payload.validated_data['items']:
            client_id = item['client_id']
            if item.get('is_deleted'):
                ShoppingListItem.objects.filter(user=request.user, client_id=client_id).delete()
                continue

            defaults = {
                key: value
                for key, value in item.items()
                if key not in {'client_id', 'is_deleted'}
            }
            market_price_id = item.get('market_price')
            if market_price_id:
                try:
                    defaults['market_price'] = MarketPrice.objects.get(id=market_price_id)
                except MarketPrice.DoesNotExist:
                    defaults['market_price'] = None
            elif defaults.get('item_name'):
                defaults['market_price'] = resolve_market_price(request.user, defaults['item_name'])
            ShoppingListItem.objects.update_or_create(
                user=request.user,
                client_id=client_id,
                defaults=defaults,
            )

        serializer = self.get_serializer(self.get_queryset(), many=True)
        return Response(serializer.data)



class RecipeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Recipe.objects.prefetch_related("ingredients__ingredient__market_item").all()
    serializer_class = RecipeSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    lookup_field = "slug"

    def get_serializer_context(self):
        context = super().get_serializer_context()
        user = self.request.user
        if user and user.is_authenticated:
            overrides = MarketPrice.objects.filter(user=user, parent_item__isnull=False)
            context["user_overrides"] = {o.parent_item_id: o for o in overrides}
        else:
            context["user_overrides"] = {}
        return context
