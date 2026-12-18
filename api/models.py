import uuid
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.validators import MinValueValidator
from django.utils import timezone

from django.db import models

# Create your models here.

class MarketPrice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="user_overrides"
    )

    parent_item = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="market_prices"
    )

    item_name = models.CharField(max_length=150)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    unit = models.CharField(max_length=50)
    image_url = models.URLField(max_length=500, null=True,blank=True)
    currency = models.CharField(max_length=10,default="UGX")

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user','parent_item'],
                condition=models.Q(parent_item__isnull=False),
                name='unique_user_item_override'
            )
        ]

    def __str__(self):
        owner = self.user.email if self.user else "DEFAULT"
        return f"{self.item_name} ({self.price} {self.currency}/{self.unit} - [{owner}])"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="campusbite_profile",
    )
    avatar_url = models.URLField(max_length=500, null=True, blank=True)

    def __str__(self):
        return f"Profile for {self.user}"


class EmailOTP(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_otp"
    )
    code = models.CharField(max_length=4)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def generate_for_user(cls, user):
        code = f"{secrets.randbelow(10**4):04d}"
        otp, _ = cls.objects.update_or_create(
            user=user,
            defaults={"code": code, "attempts": 0, "sent_at": timezone.now()},
        )
        return otp

    def is_expired(self):
        return timezone.now() >= self.sent_at + timedelta(minutes=10)

    def can_resend(self):
        return timezone.now() >= self.sent_at + timedelta(seconds=60)